"""Offline V7 candidate selection and inference. No access to live services."""
import json
import sys
from pathlib import Path

import numpy as np
import torch
from scipy.special import softmax

from train import BEST, HERE, ROOT, SOURCE, TASKS, V5, VAL, digest, encode, infer, load_expert, read_rows
from evaluate import check_splits, metrics, subset

sys.path.insert(0, str(V5))
from eval_v5 import EMAP, GOLD, SMAP, TEST, load_model, predict
from train_v5 import OUT_ROOT

# Weights in V5-C, MacBERT, V5-A, V5-B order. Small fixed set to avoid a fine grid.
NAMES = ("V5-C", "MacBERT", "V5-A", "V5-B")
PROFILES = {
    "V5-C": (1, 0, 0, 0),
    "MacBERT": (0, 1, 0, 0),
    "V5-ensemble": (2, 0, 1, 1),
    "pair": (1, 1, 0, 0),
    "pair-mac": (1, 2, 0, 0),
    "trio": (1, 2, 1, 0),
    "all": (1, 1, 1, 1),
    "all-mac": (1, 3, 1, 1),
}
RECIPE = ROOT / "recipe.json"


def fingerprints(names):
    files = {name: Path(OUT_ROOT) / name / "model.safetensors" for name in names}
    if "MacBERT" in names:
        files.update({"MacBERT": BEST, "vocab": SOURCE / "vocab.txt", "config": SOURCE / "config.json"})
    return {name: digest(path) for name, path in files.items()}


def experts(texts, names=NAMES):
    result = {}
    for name in names:
        if name == "MacBERT":
            model = load_expert(True)
            s, e, v = infer(model, encode(texts))
        else:
            tok, model = load_model(str(Path(OUT_ROOT) / name))
            with torch.inference_mode():
                s, e, v = predict(tok, model.requires_grad_(False).eval(), texts)
        del model
        result[name] = softmax(s, axis=1), softmax(e, axis=1), v
    return result


def fuse(raw, weights):
    heads = []
    for i, spec in enumerate(weights):
        total = sum(spec.values())
        mix = sum(raw[name][i] * (weight / total) for name, weight in spec.items())
        heads.append(mix)
    # Retain all V5-C urgent calls; additional urgent predictions can arise from the ensemble.
    baseline = raw["V5-C"][1]
    urgent = baseline.argmax(axis=1) == 2
    heads[1][urgent] = baseline[urgent]
    return tuple(heads)


def predict_texts(texts):
    recipe = json.loads(RECIPE.read_text(encoding="utf8"))
    if not texts:
        return []
    names = recipe["models"]
    if fingerprints(names) != recipe["sha256"]:
        raise ValueError("Checkpoint changed since selection")
    s, e, v = fuse(experts(texts, names), recipe["weights"])
    sentiments = {i: name for name, i in SMAP.items()}
    risks = {i: name for name, i in EMAP.items()}
    return [{"sentiment": sentiments[i], "emergency": risks[j], "valence": float(value)}
            for i, j, value in zip(s.argmax(1), e.argmax(1), v)]


def profile(name):
    return {key: value for key, value in zip(NAMES, PROFILES[name]) if value}


def select(labels, candidates):
    scores = {key: metrics(labels, preds) for key, preds in candidates.items()}
    base = scores["V5-C"]
    # Prevent a reduction in urgent recall or an increase in weighted urgent errors.
    eligible = [key for key, m in scores.items() if m["urgent_cost"] <= base["urgent_cost"]
                and m["urgent_fn"] <= base["urgent_fn"]]
    return [max(scores, key=lambda key: scores[key]["sentiment_macro_f1"]),
            max(eligible, key=lambda key: scores[key]["emergency_macro_f1"]),
            min(scores, key=lambda key: scores[key]["valence_mae"])]


def validate():
    rows = read_rows(VAL)
    y = tuple(np.array([r[key] for r in rows]) for key in TASKS)
    raw = experts([r["text"] for r in rows])
    candidates = {key: fuse(raw, [profile(key)] * 3) for key in PROFILES}
    oof = {}
    for seed, folds in check_splits(y).items():
        predictions = tuple(np.empty_like(p) for p in raw["V5-C"])
        choices = []
        for train, test in folds:
            chosen = select(subset(y, train), {k: subset(p, train) for k, p in candidates.items()})
            choices.append(chosen)
            for i, name in enumerate(chosen):
                predictions[i][test] = candidates[name][i][test]
        oof[seed] = {"profiles": choices, "metrics": metrics(y, predictions)}
    chosen = select(y, candidates)
    weights = [profile(name) for name in chosen]
    names = [name for name in NAMES if name == "V5-C" or any(name in spec for spec in weights)]
    recipe = {"models": names, "profiles": chosen, "weights": weights, "sha256": fingerprints(names)}
    report = {"expert_epochs": json.loads((ROOT / "epochs.json").read_text(encoding="utf8")),
              "standalone_validation": {key: metrics(y, p) for key, p in raw.items()},
              "validation": {key: metrics(y, p) for key, p in candidates.items()},
              "selection_oof": oof, "recipe": recipe, "fit_validation": metrics(y, fuse(raw, weights))}
    temp = RECIPE.with_suffix(".tmp")
    temp.write_text(json.dumps(recipe, indent=2), encoding="utf8")
    temp.replace(RECIPE)
    print("Locked", chosen, report["fit_validation"], flush=True)
    return report


def paired_intervals(y, baseline, candidate):
    rng = np.random.default_rng(2026)
    sample = rng.integers(len(y[0]), size=(3000, len(y[0])))

    def scores(pred):
        result = []
        for i in (0, 1):
            actual, guess = y[i][sample], pred[i].argmax(1)[sample]
            per_class = []
            for label in range(3):
                true, predicted = actual == label, guess == label
                per_class.append(2 * (true & predicted).sum(1) /
                                 np.maximum(1, true.sum(1) + predicted.sum(1)))
            result.append(np.mean(per_class, axis=0))
        result.append(np.abs(y[2] - pred[2])[sample].mean(1))
        return np.array(result)

    diff = scores(candidate) - scores(baseline)
    return dict(zip(("sentiment_macro_f1", "emergency_macro_f1", "valence_mae"),
                    np.quantile(diff, [0.025, 0.975], axis=1).T.tolist()))


def verify(recipe):
    seen = {r["text"] for path in (VAL, V5 / "data/v5c_train.jsonl") for r in read_rows(path)}
    report = {}
    for name, path, count in (("test800", TEST, 800), ("gold308", GOLD, 308)):
        rows = read_rows(Path(path))
        texts = [r["text"] for r in rows]
        if len(rows) != count or seen.intersection(texts):
            raise ValueError(f"Size or overlap check failed for {name}")
        y = (np.array([SMAP[r["sentiment"]] for r in rows]),
             np.array([EMAP[r["emergency"]] for r in rows]),
             np.array([float(r.get("valence", 0)) for r in rows]))
        raw = experts(texts, list(dict.fromkeys([*recipe["models"], "MacBERT"])))
        base = raw["V5-C"]
        candidate = fuse(raw, recipe["weights"])
        original = base[1].argmax(1) == 2
        if not np.all(candidate[1][original].argmax(1) == 2):
            raise RuntimeError("Urgent downgrade")
        results = {"V5-C": metrics(y, base), "MacBERT": metrics(y, raw["MacBERT"]),
                   "V7": metrics(y, candidate)}
        if name == "test800":
            results["paired_delta_95ci"] = paired_intervals(y, base, candidate)
        else:
            for m in results.values():
                m.pop("valence_mae")
        report[name] = results
        print(name, results, flush=True)
    return report


if __name__ == "__main__":
    report = validate()
    report.update(verify(report["recipe"]))
    (HERE / "results.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n",
                                       encoding="utf8")

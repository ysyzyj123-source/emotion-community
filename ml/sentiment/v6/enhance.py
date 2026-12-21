"""Select individual heads on validation OOF predictions, then refit and verify on test800."""
import json
import sys

import joblib
import numpy as np
from sklearn.linear_model import HuberRegressor, LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from evaluate import SEEDS, check_splits, metrics, subset
from fusion import TASKS, fit, predict, prepare
from infer import HERE, LOCAL, V5, VAL, digest, read_rows

OPTIONS = ("V5-C", "V6-D", "entropy", "linear", "mlp", "blend", "V5-calibrated")
KEYS = ("sentiment_macro_f1", "emergency_macro_f1", "valence_mae")


def design(x, a, b, single):
    # Centered log probabilities retain information in saturated softmax outputs.
    columns = [] if single else [x]
    for expert in ([b] if single else [a, b]):
        for p in expert[:2]:
            logits = np.log(p.clip(1e-12))
            columns.append(logits - logits.mean(axis=1, keepdims=True))
        columns.append(expert[2][:, None])
    return np.column_stack(columns)


def train(x, a, b, y, seed):
    models = {"V6-D": fit("V6-D", x, a, b, y, seed)}
    for method in ("linear", "mlp", "V5-calibrated"):
        data = design(x, a, b, method == "V5-calibrated")
        heads = []
        for task, target in enumerate(y):
            mask = target != 2 if task == 1 else np.ones(len(x), dtype=bool)
            if task == 2:
                if method == "mlp":
                    break
                estimator = HuberRegressor(alpha=10, max_iter=1000)
            elif method == "mlp":
                estimator = MLPClassifier(hidden_layer_sizes=(16,), alpha=1,
                                          early_stopping=True, random_state=seed,
                                          max_iter=400, n_iter_no_change=20)
            else:
                estimator = LogisticRegression(alpha=10, max_iter=500)
            heads.append(make_pipeline(StandardScaler(), estimator).fit(data[mask], target[mask]))
        models[method] = heads
    return models


def outputs(models, x, a, b):
    out = {"V5-C": b, "V6-D": predict(models["V6-D"], x, a, b)}
    entropy = predict({"method": "V6-A", "columns": list(range(20))}, x, a, b)
    out["entropy"] = tuple(0.8 * p + 0.2 * q for p, q in zip(b, entropy))
    for method in ("linear", "mlp", "V5-calibrated"):
        data = design(x, a, b, method == "V5-calibrated")
        heads = models[method]
        sentiment, risk = [head.predict_proba(data) for head in heads[:2]]
        valence = heads[2].predict(data).clip(-10, 10) if len(heads) == 3 else b[2]
        out[method] = (sentiment, np.column_stack((risk, np.zeros(len(x)))), valence)
    out["blend"] = tuple(0.5 * p + 0.3 * q + 0.2 * r
                         for p, q, r in zip(out["linear"], out["mlp"], out["entropy"]))
    # Decision scores only. Keep the original V5-C urgent set exactly.
    urgent = b[1].argmax(axis=1) == 2
    for method in ("entropy", "linear", "mlp", "blend", "V5-calibrated"):
        risk = out[method][1]
        risk[:, 2] = 0
        risk /= risk.sum(axis=1, keepdims=True)
        risk[urgent] = b[1][urgent]
    return out


def combine(out, chosen):
    return tuple(out[method][i] for i, method in enumerate(chosen))


def select(a, b, x, y):
    runs = {}
    for seed, folds in check_splits(y).items():
        oof = {name: tuple(np.empty_like(p) for p in b) for name in OPTIONS}
        for train_idx, test in folds:
            models = train(x[train_idx], subset(a, train_idx), subset(b, train_idx),
                           subset(y, train_idx), seed)
            out = outputs(models, x[test], subset(a, test), subset(b, test))
            for name in OPTIONS:
                for dest, pred in zip(oof[name], out[name]):
                    dest[test] = pred
        runs[seed] = oof
    scores = {name: [metrics(y, run[name]) for run in runs.values()] for name in OPTIONS}
    chosen = []
    for key in KEYS:
        def score(name):
            values = [m[key] for m in scores[name]]
            return np.mean(values) * (-1 if key == "valence_mae" else 1)
        chosen.append(max(OPTIONS, key=score))
    scores["V6-plus"] = [metrics(y, combine(run, chosen)) for run in runs.values()]
    for name, rows in scores.items():
        print(name, [round(float(np.mean([r[k] for r in rows])), 5) for k in KEYS])
    return chosen, scores


def test800(manifest, package):
    sys.path.insert(0, str(V5))
    import torch
    from eval_v5 import TEST, SMAP, EMAP, load_model, predict as infer
    from train_v5 import CKPT, OUT_ROOT
    from pathlib import Path

    rows = read_rows(Path(TEST))
    texts = [row["text"] for row in rows]
    seen = {r["text"] for path in (VAL, V5 / "data/v5c_train.jsonl") for r in read_rows(path)}
    if len(rows) != 800 or seen.intersection(texts):
        raise ValueError("Check test size and overlap")
    raw = {"text_length": np.array(list(map(len, texts)))}
    for name, path in (("V3", Path(CKPT)), ("V5-C", Path(OUT_ROOT) / "V5-C")):
        if digest(path / "model.safetensors") != manifest["weights_sha256"][name]:
            raise ValueError("Checkpoint mismatch")
        tok, model = load_model(str(path), is_v3=name == "V3")
        with torch.inference_mode():
            preds = infer(tok, model.requires_grad_(False).eval(), texts)
        for task, pred in zip(TASKS, preds):
            raw[f"{name}_{task}"] = pred
        del model
    a, b, x = prepare(raw)
    out = outputs(package["models"], x, a, b)
    out["V6-plus"] = combine(out, package["chosen"])
    labels = (np.array([SMAP[r["sentiment"]] for r in rows]),
              np.array([EMAP[r["emergency"]] for r in rows]),
              np.array([float(r["valence"]) for r in rows]))
    return {name: metrics(labels, out[name]) for name in ("V5-C", "V6-D", "V6-plus")}


def main():
    with np.load(LOCAL / "predictions.npz") as raw:
        manifest = json.loads(raw["manifest"].item())
        if digest(VAL) != manifest["validation_sha256"]:
            raise ValueError("Refresh validation predictions with infer.py")
        a, b, x = prepare(raw)
        y = tuple(raw[task] for task in TASKS)
    chosen, scores = select(a, b, x, y)
    print("Locked heads", chosen, flush=True)
    artifact = LOCAL / "v6_plus.joblib"
    package = {"models": train(x, a, b, y, SEEDS[0]), "chosen": chosen, "source": manifest}
    joblib.dump(package, artifact)
    test = test800(manifest, joblib.load(artifact))
    print(test)
    report = {"chosen": chosen, "seeds": SEEDS, "oof": scores, "test800": test}
    (HERE / "plus_results.json").write_text(json.dumps(report, indent=2, allow_nan=False)
                                            + "\n", encoding="utf-8")


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        main()

"""Evaluate V6 protocols with paired, repeated five-fold out-of-fold predictions."""

from collections import Counter
import json

import joblib
import numpy as np
from sklearn import __version__ as sklearn_version
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.model_selection import StratifiedKFold
from threadpoolctl import threadpool_limits

from fusion import FEATURE_GROUPS, FEATURE_NAMES, FN_COST, TASKS, fit, predict, prepare
from infer import HERE, LOCAL, VAL, digest


SEEDS = (42, 123, 2026)
FOLDS = 5
METHODS = {method: (method, {}) for method in
           ("V3", "V5-C", "V6-A", "V6-B", "V6-C", "V6-D")}
METHODS["V5-C threshold-only"] = ("V6-D", {"risk_gate": False, "rescue_v3": False})
SENTIMENT_F1_TOLERANCE = 0.005
VALENCE_MAE_TOLERANCE = 0.02


def metrics(labels, predictions):
    sentiment, risk, valence = predictions
    s_true, e_true, v_true = labels
    s_pred, e_pred = sentiment.argmax(axis=1), risk.argmax(axis=1)
    confusion = confusion_matrix(e_true, e_pred, labels=[0, 1, 2])
    tp = int(confusion[2, 2])
    fn = int(confusion[2, :2].sum())
    fp = int(confusion[:2, 2].sum())
    return {
        "sentiment_acc": accuracy_score(s_true, s_pred),
        "sentiment_macro_f1": f1_score(s_true, s_pred, labels=[0, 1, 2], average="macro"),
        "emergency_macro_f1": f1_score(e_true, e_pred, labels=[0, 1, 2], average="macro"),
        "urgent_recall": tp / (tp + fn),
        "urgent_precision": tp / (tp + fp) if tp + fp else 0.0,
        "urgent_tp": tp,
        "urgent_fn": fn,
        "urgent_fp": fp,
        "urgent_cost": FN_COST * fn + fp,
        "valence_mae": float(np.abs(valence - v_true).mean()),
    }


def subset(arrays, indices):
    return tuple(a[indices] for a in arrays)


def evaluate(method, options, x, v3, v5, labels, splits):
    runs = {}
    for seed, folds in splits.items():
        predictions = tuple(np.empty_like(p) for p in v5)
        fold_results = []
        for fold, (train, test) in enumerate(folds, start=1):
            candidate = fit(method, x[train], subset(v3, train), subset(v5, train),
                            subset(labels, train), seed, **options)
            base = subset(v5, test)
            outputs = predict(candidate, x[test], subset(v3, test), base)
            if method == "V6-D":
                baseline_urgent = base[1].argmax(axis=1) == 2
                if not (outputs[1][baseline_urgent].argmax(axis=1) == 2).all():
                    raise RuntimeError("V6-D downgraded a V5-C urgent prediction")
            for dest, output in zip(predictions, outputs, strict=True):
                dest[test] = output
            fold_results.append({"fold": fold, "train_n": len(train), "test_n": len(test),
                                 "threshold": candidate.get("threshold"),
                                 "metrics": metrics(subset(labels, test), outputs)})
        runs[str(seed)] = {"oof": metrics(labels, predictions), "folds": fold_results}
    pooled = [run["oof"] for run in runs.values()]
    return {
        "runs": runs,
        "mean": {key: float(np.mean([m[key] for m in pooled])) for key in pooled[0]},
        "std": {key: float(np.std([m[key] for m in pooled], ddof=1)) for key in pooled[0]},
    }


def check_splits(labels):
    # Pool rare joint strata by risk, retaining stratification over all three risk labels.
    sentiment, risk, _ = labels
    joint = list(zip(sentiment, risk))
    counts = Counter(joint)
    common = {e: max((key for key in counts if key[1] == e), key=counts.get)
              for e in np.unique(risk)}
    merged = [key if counts[key] >= FOLDS else common[key[1]] for key in joint]
    strata = np.array([f"{s}_{e}" for s, e in merged])
    if min(Counter(strata).values()) < FOLDS:
        raise ValueError("Cannot stratify a validation class across all five folds")
    splits = {}
    for seed in SEEDS:
        cv = StratifiedKFold(n_splits=FOLDS, shuffle=True, random_state=seed)
        folds = list(cv.split(strata, strata))
        held_out = np.concatenate([test for _, test in folds])
        if not np.array_equal(np.sort(held_out), np.arange(len(risk))):
            raise RuntimeError("Each seed must predict every row exactly once")
        for train, test in folds:
            if np.intersect1d(train, test).size or set(risk[test]) != {0, 1, 2}:
                raise RuntimeError("Invalid validation fold")
        splits[seed] = folds
    return splits


def rank(result):
    mean = result["mean"]
    return (mean["urgent_cost"], -mean["urgent_recall"], -mean["emergency_macro_f1"],
            -mean["sentiment_macro_f1"], mean["valence_mae"])


def choose(results):
    base = results["V5-C"]
    candidates = sorted((name for name in results if name.startswith("V6-")),
                        key=lambda name: rank(results[name]))
    eligible = []
    for name in candidates:
        result = results[name]
        no_recall_drop = all(run["oof"]["urgent_fn"] <= base["runs"][seed]["oof"]["urgent_fn"]
                             for seed, run in result["runs"].items())
        if (no_recall_drop
                and result["mean"]["sentiment_macro_f1"] >=
                base["mean"]["sentiment_macro_f1"] - SENTIMENT_F1_TOLERANCE
                and result["mean"]["valence_mae"] <=
                base["mean"]["valence_mae"] + VALENCE_MAE_TOLERANCE):
            eligible.append(name)
    best = (eligible or candidates)[0]
    selected = best if eligible and rank(results[best]) < rank(base) else "V5-C"
    return {"best_v6": best, "selected": selected, "eligible_v6": eligible}


def ablations(best):
    method, _ = METHODS[best]
    variants = {}
    if method in ("V6-B", "V6-C", "V6-D"):
        variants.update({f"without {group}": (method, {"drop_group": group})
                         for group in FEATURE_GROUPS})
    if method == "V6-D":
        variants.update({
            "without nonurgent gate": (method, {"risk_gate": False}),
            "without threshold rescue": (method, {"risk_rescue": False}),
            "without V3 rescue signal": (method, {"rescue_v3": False}),
        })
    if method == "V6-A":
        variants["V6-A with uniform weights"] = ("mean", {})
    return variants


def main():
    with np.load(LOCAL / "predictions.npz", allow_pickle=False) as raw:
        manifest = json.loads(raw["manifest"].item())
        if manifest["validation_sha256"] != digest(VAL):
            raise ValueError("Validation file changed after inference")
        v3, v5, x = prepare(raw)
        labels = tuple(raw[task] for task in TASKS)
    if x.shape != (1340, 20) or not np.isfinite(x).all():
        raise ValueError(f"Invalid gate features: {x.shape}")
    splits = check_splits(labels)
    results = {}
    for name, (method, options) in METHODS.items():
        results[name] = evaluate(method, options, x, v3, v5, labels, splits)
        print(name, results[name]["mean"], flush=True)
    selection = choose(results)
    best = selection["best_v6"]
    removed = {}
    for name, (method, options) in ablations(best).items():
        removed[name] = evaluate(method, options, x, v3, v5, labels, splits)
        print(name, removed[name]["mean"], flush=True)
    # Refit after reporting fold-held-out results. Never score this fit on its training labels.
    candidate = fit(best, x, v3, v5, labels, SEEDS[0])
    package = {"candidate": candidate, "features": FEATURE_NAMES, "source": manifest,
               "sklearn": sklearn_version, "refit_seed": SEEDS[0]}
    artifact = LOCAL / "best_v6.joblib"
    joblib.dump(package, artifact)
    loaded = joblib.load(artifact)
    for a, b in zip(predict(candidate, x, v3, v5),
                    predict(loaded["candidate"], x, v3, v5), strict=True):
        np.testing.assert_array_equal(a, b)
        if a.ndim == 2:
            np.testing.assert_allclose(a.sum(axis=1), 1.0)
    report = {
        "inference": manifest,
        "features": FEATURE_GROUPS,
        "folds": FOLDS,
        "seeds": SEEDS,
        "sklearn": sklearn_version,
        "selection": selection,
        "selection_limits": {"urgent_fn_cost": FN_COST, "urgent_fp_cost": 1,
                             "sentiment_macro_f1_drop": SENTIMENT_F1_TOLERANCE,
                             "valence_mae_increase": VALENCE_MAE_TOLERANCE,
                             "urgent_recall_drop_per_seed": 0},
        "runs": results,
        "ablations": removed,
        "best_v6_refit": {"method": best, "seed": SEEDS[0],
                          "risk_threshold": candidate.get("threshold"),
                          "artifact": artifact.relative_to(HERE).as_posix(),
                          "roundtrip_verified": True},
    }
    path = HERE / "results.json"
    path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(selection, flush=True)


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        main()

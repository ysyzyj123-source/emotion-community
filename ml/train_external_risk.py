"""Import SOS-HL-1K and train an isolated binary risk head on frozen Empathia BERT."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score
import torch

ML = Path(__file__).resolve().parent
sys.path[:0] = [str(ML / "sentiment"), str(ML.parent / "backend")]

import server
from app.services.risk_recheck import apply_risk_recheck
from app.services.sentiment_fusion import sentiment_fusion
from prepare_upgrade import key, load

LABELS = {"低自杀风险": 0, "高自杀风险": 1}


def import_source(archive, blocked):
    datasets = {}
    audit = {}
    seen = set(blocked)
    with ZipFile(archive) as source:
        for split in ("val", "train"):
            suffix = f"/data/suicide/suicide_{split}.jsonl"
            entry, = (name for name in source.namelist() if name.endswith(suffix))
            raw = source.read(entry)
            records = []
            counts = Counter()
            for line in raw.decode("utf-8-sig").splitlines():
                messages = {m["role"]: m["content"] for m in json.loads(line)["messages"]}
                row = {
                    "text": messages["user"].strip(), "risk": LABELS[messages["assistant"].strip()],
                    "source": "SOS-HL-1K", "split": split,
                }
                normalized = key(row)
                if not normalized or normalized in seen:
                    counts["excluded"] += 1
                    continue
                seen.add(normalized)
                records.append(row)
                counts[str(row["risk"])] += 1
            datasets[split] = records
            audit[split] = {"sha256": hashlib.sha256(raw).hexdigest(), **counts}
    return datasets, audit


def encode(rows):
    vectors = []
    with torch.inference_mode():
        for i in range(0, len(rows), 32):
            batch = server.tokenizer(
                [r["text"] for r in rows[i:i + 32]],
                padding=True, truncation=True, max_length=128, return_tensors="pt",
            ).to(server.device)
            vectors.append(server.model.bert(**batch).pooler_output.cpu().numpy())
    return np.concatenate(vectors)


def actual_urgent(rows):
    predictions = []
    for row in rows:
        text = row["text"]
        result = apply_risk_recheck(text, sentiment_fusion(text, server.infer(text)))
        predictions.append(int(result["emergency"] == "紧急"))
    return predictions


def metrics(truth, predicted, probability=None):
    report = classification_report(truth, predicted, labels=[0, 1], output_dict=True, zero_division=0)
    result = dict(accuracy=report["accuracy"], macro_f1=report["macro avg"]["f1-score"],
                  precision_high=report["1"]["precision"], recall_high=report["1"]["recall"],
                  confusion=confusion_matrix(truth, predicted, labels=[0, 1]).tolist())
    if probability is not None:
        result["roc_auc"] = roc_auc_score(truth, probability)
    return result


def compare_mixed(folder, splits, gold):
    campus = [r for r in load("upgrade/sentiment_train") if r.get("emergency_loss_mask", 1)]

    def urgent(row):
        return int(row["emergency"] in (2, "urgent", "紧急"))

    external = splits["train"]
    val = splits["val"]
    campus_x, external_x, gold_x, val_x = map(encode, (campus, external, gold, val))
    campus_y = np.array([urgent(r) for r in campus])
    external_y = np.array([r["risk"] for r in external])
    external_weight = 0.2
    trials = (
        ("campus_only", campus_x, campus_y, np.ones(len(campus_y))),
        ("campus_plus_external", np.concatenate([campus_x, external_x]),
         np.concatenate([campus_y, external_y]),
         np.concatenate([np.ones(len(campus_y)), np.full(len(external_y), external_weight)])),
    )
    evaluation = (
        ("campus_gold", gold_x, [urgent(r) for r in gold]),
        ("official_validation", val_x, [r["risk"] for r in val]),
    )
    comparison = {}
    for name, features, labels, weights in trials:
        classifier = LogisticRegression(C=1.0, class_weight="balanced", max_iter=1000)
        classifier.fit(features, labels, sample_weight=weights)
        joblib.dump(classifier, folder / f"{name}.joblib")
        results = {}
        for split, eval_x, truth in evaluation:
            probability = classifier.predict_proba(eval_x)[:, 1]
            results[split] = metrics(truth, probability >= 0.5, probability)
        comparison[name] = results
    report = dict(campus_training_count=len(campus), external_training_count=len(external),
                  external_sample_weight=external_weight, comparison=comparison)
    (folder / "mixed_metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Mixed comparison", json.dumps(report), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--compare-mixed", action="store_true")
    args = parser.parse_args()
    import os
    os.environ.pop("DEEPSEEK_API_KEY", None)
    gold = load("upgrade/sentiment_gold")
    blocked = {key(r) for name in ("train", "val", "gold") for r in load("upgrade/sentiment_" + name)}
    blocked.update(key(r) for r in load("sentiment/risk/risk_hard_test"))
    splits, audit = import_source(args.archive, blocked)

    args.output.mkdir(parents=True, exist_ok=False)
    for split, rows in splits.items():
        (args.output / f"{split}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print("Imported", audit, flush=True)

    server.load_model()
    train = splits["train"]
    val = splits["val"]
    classifier = LogisticRegression(C=1.0, class_weight="balanced", max_iter=1000)
    classifier.fit(encode(train), [r["risk"] for r in train])
    joblib.dump(classifier, args.output / "binary_risk_head.joblib")
    report = {"audit": audit, "encoder": server.MODEL_VERSION, "threshold": 0.5, "evaluation": {}}
    for name, rows, truth in (
        ("official_validation", val, [r["risk"] for r in val]),
        ("campus_gold_urgent", gold, [int(r["emergency"] == "urgent") for r in gold]),
    ):
        probabilities = classifier.predict_proba(encode(rows))[:, 1]
        report["evaluation"][name] = {
            "candidate": metrics(truth, probabilities >= 0.5, probabilities),
            "current_urgent_signal": metrics(truth, actual_urgent(rows)),
        }
        print(name, json.dumps(report["evaluation"][name]), flush=True)
    (args.output / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if args.compare_mixed:
        compare_mixed(args.output, splits, gold)


if __name__ == "__main__":
    main()

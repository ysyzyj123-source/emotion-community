"""Fine-tune the existing V3 risk head and compare using the live inference policy."""
import argparse
import json
import os
from pathlib import Path

import torch

from train_external_risk import (
    ML, apply_risk_recheck, encode, key, load, sentiment_fusion, server,
)

LABELS = ("normal", "attention", "urgent")
TRANSLATED = ("正常", "关注", "紧急")


def label(row):
    value = row["emergency"]
    return ((LABELS if value in LABELS else TRANSLATED).index(value)
            if isinstance(value, str) else value)


def evaluate(rows):
    matrix = [[0] * 3 for _ in LABELS]
    for row in rows:
        text = row["text"]
        result = apply_risk_recheck(text, sentiment_fusion(text, server.infer(text)))
        matrix[label(row)][TRANSLATED.index(result["emergency"])] += 1
    return {
        "accuracy": sum(matrix[i][i] for i in range(3)) / len(rows),
        "urgent_hits": matrix[2][2],
        "urgent_total": sum(matrix[2]),
        "urgent_false_positives": matrix[0][2] + matrix[1][2],
        "confusion": matrix,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    os.environ.pop("DEEPSEEK_API_KEY", None)
    torch.manual_seed(731)
    train = [r for r in load("upgrade/sentiment_train") if r.get("emergency_loss_mask", 1)]
    validation = load("upgrade/sentiment_val")
    gold = load("upgrade/sentiment_gold")
    hard = load("sentiment/risk/risk_hard_test")
    boundary = []
    for line in (ML / "data/sentiment/gold/campus_risk_boundary_holdout.tsv").read_text(
            encoding="utf-8-sig").splitlines():
        emergency, text = line.split("\t", 1)
        text = text.replace("|", "今天食堂的汤很淡，下午照常上课。" * 36)
        boundary.append({"emergency": emergency, "text": text})
    blocked = {key(row) for row in validation + gold + hard + boundary}
    train = [row for row in train if key(row) not in blocked]
    if len({key(row) for row in boundary}) != len(boundary):
        raise ValueError("Duplicate boundary cases")
    server.load_model()
    head = server.model.emergency_head
    baseline_state = {name: value.detach().clone() for name, value in head.state_dict().items()}
    x = torch.from_numpy(encode(train)).to(server.device)
    y = torch.tensor([label(row) for row in train], device=server.device)
    validation_before = evaluate(validation)
    print("validation baseline", validation_before, flush=True)

    optimizer = torch.optim.AdamW(head.parameters(), lr=3e-5)
    if torch.is_inference(x):
        x = x.clone()
    result = None
    trials = []
    for epoch in range(1, 4):
        for indices in torch.randperm(len(y), device=y.device).split(64):
            optimizer.zero_grad()
            loss = torch.nn.functional.cross_entropy(head(x[indices]), y[indices])
            loss.backward()
            optimizer.step()
        current = evaluate(validation)
        current["epoch"] = epoch
        trials.append(current)
        print("validation candidate", current, flush=True)
        if current["urgent_false_positives"] <= validation_before["urgent_false_positives"]:
            score = (current["urgent_hits"], current["accuracy"])
            if result is None or score > result[0]:
                result = score, epoch, {name: value.detach().clone() for name, value in head.state_dict().items()}
    if result is None:
        raise RuntimeError("All candidates introduced new urgent false positives on validation.")

    report = {
        "train_count": len(train), "selected_epoch": result[1], "validation_baseline": validation_before,
        "validation_trials": trials,
    }
    for name, rows in (("gold", gold), ("risk_hard", hard), ("new_boundary", boundary)):
        head.load_state_dict(baseline_state)
        before = evaluate(rows)
        head.load_state_dict(result[2])
        after = evaluate(rows)
        report[name] = {"baseline": before, "candidate": after}
        print(name, json.dumps(report[name], ensure_ascii=False), flush=True)
    torch.save({name: value.cpu() for name, value in result[2].items()}, args.output / "risk_head.pt")
    (args.output / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

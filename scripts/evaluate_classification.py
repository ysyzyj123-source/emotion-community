"""Measure offline model accuracy against the project's fixed label sets."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.risk_recheck import apply_risk_recheck
from app.services.sentiment_fusion import sentiment_fusion


SENTIMENT_LABELS = ("负向", "正向", "中性")
RISK_LABELS = ("正常", "关注", "紧急")
SENTIMENT_MAP = dict(zip(("negative", "positive", "neutral"), SENTIMENT_LABELS))
RISK_MAP = dict(zip(("normal", "attention", "urgent"), RISK_LABELS))
SPLITS = {
    "val": "ml/data/upgrade/sentiment_val.jsonl",
    "gold": "ml/data/upgrade/sentiment_gold.jsonl",
    "hard": "ml/data/sentiment/risk/risk_hard_test.jsonl",
}
TOPIC_GOLD = "ml/sentiment/人工训练数据/topic_gold_test.jsonl"


def read_rows(path):
    with (ROOT / path).open(encoding="utf-8-sig") as source:
        return [json.loads(line) for line in source if line.strip()]


def label(value, ordered, translated):
    return ordered[value] if isinstance(value, int) else translated[value]


def predict(session, url, text):
    response = session.post(url, json={"text": text}, timeout=30)
    response.raise_for_status()
    result = response.json()
    if not result.get("model_version"):
        raise ValueError(f"Missing model version from {url}")
    return result


def summarize(matrix):
    total = sum(matrix.values())
    correct = sum(count for (truth, predicted), count in matrix.items() if truth == predicted)
    return {
        "correct": correct,
        "total": total,
        "accuracy": correct / total,
        "confusion": [
            {"expected": truth, "actual": predicted, "count": count}
            for (truth, predicted), count in sorted(matrix.items())
        ],
    }


def evaluate(topics, splits):
    sentiment_url = "http://127.0.0.1:5051/predict"
    topic_url = "http://127.0.0.1:5052/predict"
    reports = {}
    with requests.Session() as session:
        session.trust_env = False
        for split in splits:
            sentiment, risk = Counter(), Counter()
            for row in read_rows(SPLITS[split]):
                text = row["text"]
                raw = predict(session, sentiment_url, text)
                result = apply_risk_recheck(text, sentiment_fusion(text, raw))
                expected_sentiment = label(row["sentiment"], SENTIMENT_LABELS, SENTIMENT_MAP)
                expected_risk = label(row["emergency"], RISK_LABELS, RISK_MAP)
                sentiment[expected_sentiment, result["final_sentiment"]] += 1
                risk[expected_risk, result["emergency"]] += 1
            urgent_count = sum(count for (truth, _), count in risk.items() if truth == "紧急")
            reports[split] = {
                "sentiment": summarize(sentiment),
                "risk": summarize(risk),
                "urgent_recall": risk["紧急", "紧急"] / urgent_count,
            }
        if topics:
            matrix = Counter()
            for row in read_rows(TOPIC_GOLD):
                result = predict(session, topic_url, row["text"])
                matrix[row["primary_category"], result["final_category"]] += 1
            reports["topic_gold"] = {"topic": summarize(matrix)}
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", action="append", choices=SPLITS)
    parser.add_argument("--topic", action="store_true", help="include the 300-post topic gold set")
    parser.add_argument("--minimum", type=float, default=0.98)
    args = parser.parse_args()
    if not 0 < args.minimum <= 1:
        parser.error("--minimum must be in (0, 1]")
    os.environ.pop("DEEPSEEK_API_KEY", None)
    reports = evaluate(args.topic, args.split or ["gold"])
    print(json.dumps(reports, ensure_ascii=False, indent=2))
    scores = [
        metric["accuracy"] if isinstance(metric, dict) else metric
        for report in reports.values()
        for metric in report.values()
    ]
    return 0 if all(score >= args.minimum for score in scores) else 1


if __name__ == "__main__":
    sys.exit(main())

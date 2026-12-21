# -*- coding: utf-8 -*-
"""合并独立测试集 800 为 独立测试集800.jsonl（id T0001..T0800）。"""
import os, json, glob

HERE = os.path.dirname(os.path.abspath(__file__))
TS = os.path.join(HERE, "_tests")
man = json.load(open(os.path.join(TS, "manifest.json"), encoding="utf-8"))
rows = []
for s in man["shards"]:
    for f in sorted(glob.glob(os.path.join(TS, s["id"] + ".part*.jsonl"))):
        for l in open(f, encoding="utf-8-sig"):
            if l.strip():
                rows.append((s["id"], json.loads(l)))
assert len(rows) == 800
out = []
for i, (sid, r) in enumerate(rows, 1):
    out.append({"id": f"T{i:04d}", "text": r["text"], "category": r["category"], "sentiment": r["sentiment"],
                "emergency": r["emergency"], "features": r.get("features", []), "shard": sid})
with open(os.path.join(HERE, "独立测试集800.jsonl"), "w", encoding="utf-8") as f:
    for r in out: f.write(json.dumps(r, ensure_ascii=False) + "\n")
print("test rows", len(out))
from collections import Counter
print("sentiment", dict(Counter(r["sentiment"] for r in out)))
print("emergency", dict(Counter(r["emergency"] for r in out)))
print("features", dict(Counter(f for r in out for f in r["features"])))

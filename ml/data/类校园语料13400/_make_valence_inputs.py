# -*- coding: utf-8 -*-
"""生成 valence 标注输入：13400 + 800 = 14200 条，切成 20 个 chunk（每块 710 条）。"""
import os, json

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "_valence")
COMBINED = os.path.join(HERE, "类校园语料13400.jsonl")
TEST = os.path.join(HERE, "独立测试集800.jsonl")

rows = [json.loads(l) for l in open(COMBINED, encoding="utf-8") if l.strip()]
rows += [json.loads(l) for l in open(TEST, encoding="utf-8") if l.strip()]
assert len(rows) == 14200 and len({r["id"] for r in rows}) == 14200

CHUNK = 710
n = 0
for k in range(0, len(rows), CHUNK):
    part = rows[k:k + CHUNK]; n += 1
    with open(os.path.join(OUT, f"input_{n:02d}.jsonl"), "w", encoding="utf-8") as f:
        for r in part:
            f.write(json.dumps({"id": r["id"], "text": r["text"], "category": r["category"],
                                "sentiment": r["sentiment"], "emergency": r["emergency"]}, ensure_ascii=False) + "\n")
    print(n, len(part), part[0]["id"], part[-1]["id"])
print("chunks:", n)

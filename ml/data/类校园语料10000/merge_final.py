# -*- coding: utf-8 -*-
"""合并 45 个 shard 的 part*.jsonl 为最终 类校园语料10000.jsonl（全局 id）。"""
import os, json, glob, hashlib, collections

HERE = os.path.dirname(os.path.abspath(__file__))
SH = os.path.join(HERE, "_shards")
OUT = os.path.join(HERE, "类校园语料10000.jsonl")

man = json.load(open(os.path.join(SH, "manifest.json"), encoding="utf-8"))
rows = []
for s in man["shards"]:
    for p in sorted(glob.glob(os.path.join(SH, s["id"] + ".part*.jsonl"))):
        for line in open(p, encoding="utf-8-sig"):
            if not line.strip():
                continue
            o = json.loads(line)
            rows.append({"text": o["text"], "category": o["category"], "sentiment": o["sentiment"],
                         "emergency": o["emergency"], "shard": s["id"]})

assert len(rows) == man["total"] == 10400, len(rows)

out_rows = []
for i, r in enumerate(rows, 1):
    out_rows.append({"id": f"{i:05d}", **r})

with open(OUT, "w", encoding="utf-8") as f:
    for r in out_rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

h = hashlib.sha256(open(OUT, "rb").read()).hexdigest()
print("wrote", OUT, "rows", len(out_rows))
print("sha256", h)
print(collections.Counter(r["category"] for r in out_rows))

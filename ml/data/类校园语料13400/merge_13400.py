# -*- coding: utf-8 -*-
"""把 类校园语料10000（10,400）与扩充 3000 合并为 类校园语料13400；另输出扩充 3000 单文件。"""
import os, json, glob

HERE = os.path.dirname(os.path.abspath(__file__))
ORIG = os.path.join(HERE, "..", "类校园语料10000", "类校园语料10000.jsonl")
EX = os.path.join(HERE, "_expand3000")
OUT_FULL = os.path.join(HERE, "类校园语料13400.jsonl")
OUT_EXP = os.path.join(HERE, "类校园语料扩充3000.jsonl")

def load_orig():
    return [json.loads(l) for l in open(ORIG, encoding="utf-8") if l.strip()]

def load_exp():
    man = json.load(open(os.path.join(EX, "manifest.json"), encoding="utf-8"))
    rows = []
    for s in man["shards"]:
        for f in sorted(glob.glob(os.path.join(EX, s["id"] + ".part*.jsonl"))):
            for l in open(f, encoding="utf-8-sig"):
                if l.strip(): rows.append(json.loads(l))
    return rows

def main():
    old = load_orig(); exp = load_exp()
    assert len(old) == 10400 and len(exp) == 3000, (len(old), len(exp))
    # old ids preserved; add features=[] for uniform schema
    full = []
    for r in old:
        full.append({"id": r["id"], "text": r["text"], "category": r["category"], "sentiment": r["sentiment"],
                     "emergency": r["emergency"], "features": r.get("features", []), "shard": r.get("shard")})
    ex = []
    for i, r in enumerate(exp, 1):
        ex.append({"id": f"{10400 + i:05d}", "text": r["text"], "category": r["category"],
                   "sentiment": r["sentiment"], "emergency": r["emergency"],
                   "features": r.get("features", []), "shard": r.get("shard")})
    full += ex
    with open(OUT_FULL, "w", encoding="utf-8") as f:
        for r in full: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(OUT_EXP, "w", encoding="utf-8") as f:
        for r in ex: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    from collections import Counter
    print("full:", len(full), "exp:", len(ex))
    print("sentiment:", dict(Counter(r["sentiment"] for r in full)))
    print("emergency:", dict(Counter(r["emergency"] for r in full)))
    print("category:", dict(Counter(r["category"] for r in full)))

if __name__ == "__main__":
    main()

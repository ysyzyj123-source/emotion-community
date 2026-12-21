# -*- coding: utf-8 -*-
"""valence 标注 QA + 合并：把 valence 写入 类校园语料13400 / 扩充3000 / 独立测试集800。"""
import os, json, collections, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
V = os.path.join(HERE, "_valence")
files = ["类校园语料13400.jsonl", "类校园语料扩充3000.jsonl", "独立测试集800.jsonl"]

def load_rows(fn):
    return [json.loads(l) for l in open(os.path.join(HERE, fn), encoding="utf-8") if l.strip()]

def main():
    vals = {}
    dup = []
    for i in range(1, 21):
        p = os.path.join(V, f"out_{i:02d}.jsonl")
        for l in open(p, encoding="utf-8"):
            if not l.strip(): continue
            o = json.loads(l); rid = o["id"]
            if rid in vals: dup.append(rid)
            vals[rid] = o["valence"]
    print("valence entries:", len(vals), "dups:", len(dup))
    rows = load_rows("类校园语料13400.jsonl") + load_rows("独立测试集800.jsonl")
    ids = [r["id"] for r in rows]
    print("missing:", len(set(ids) - set(vals)), "extra:", len(set(vals) - set(ids)))
    badtype = [k for k, v in vals.items() if not isinstance(v, (int, float)) or isinstance(v, bool)]
    print("badtype:", len(badtype))
    vals = {k: float(v) for k, v in vals.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    print("range: min %.2f max %.2f" % (min(vals.values()), max(vals.values())))
    outr = [k for k, v in vals.items() if v < -10 or v > 10]
    print("out of range:", len(outr))

    # consistency
    by = collections.defaultdict(list)
    vio = collections.Counter(); examples = collections.defaultdict(list)
    for r in rows:
        v = vals.get(r["id"]); s = r["sentiment"]; e = r["emergency"]
        by[(s, e)].append(v)
        if s == "negative" and not v < 0: vio["neg>=0"] += 1; examples["neg>=0"].append((r["id"], v, r["text"][:40]))
        if s == "positive" and not v > 0: vio["pos<=0"] += 1; examples["pos<=0"].append((r["id"], v, r["text"][:40]))
        if s == "neutral" and not (-2 <= v <= 0.8): vio["neutral_out"] += 1; examples["neutral_out"].append((r["id"], v, r["text"][:40]))
        # range sanity by emergency for negative
        if s == "negative":
            if e == "normal" and not (-4.3 <= v <= -0.8): vio["neg_normal_range"] += 1
            if e == "attention" and not (-8.2 <= v <= -3.8): vio["neg_attn_range"] += 1
            if e == "urgent" and not (-10.1 <= v <= -7.8): vio["neg_urg_range"] += 1
    print("violations:", dict(vio))
    for k, v in examples.items():
        if v: print(" ", k, v[:4])
    print("\nby sentiment/emergency:")
    for (s, e), v in sorted(by.items()):
        print(f"  {s:9s} {e:9s} n={len(v):5d} mean={sum(v)/len(v):6.2f} min={min(v):5.1f} max={max(v):5.1f} sd={statistics.pstdev(v):.2f}")
    print("\nby sentiment:")
    for s in ["negative", "neutral", "positive"]:
        v = [x for (ss, ee), arr in by.items() if ss == s for x in arr]
        print(f"  {s} n={len(v)} mean={sum(v)/len(v):.2f} min={min(v)} max={max(v)}")
    # unique values & zeros
    print("\nunique vals:", len(set(vals.values())), "zeros:", sum(1 for v in vals.values() if v == 0))
    # per-chunk mean by sentiment to detect calibration differences
    print("\nper-chunk negative mean (to spot offset):")
    for i in range(1, 21):
        inp = [json.loads(l) for l in open(os.path.join(V, f"input_{i:02d}.jsonl"), encoding="utf-8")]
        neg = [vals[x["id"]] for x in inp if x["sentiment"] == "negative"]
        pos = [vals[x["id"]] for x in inp if x["sentiment"] == "positive"]
        print(f"  chunk{i:02d} neg mean {sum(neg)/len(neg):6.2f} n{len(neg):3d} | pos mean {sum(pos)/len(pos):5.2f} n{len(pos)}")
    json.dump({"entries": len(vals), "violations": dict(vio), "out_of_range": len(outr)}, open(os.path.join(V, "qa_valence_report.json"), "w", encoding="utf-8"), ensure_ascii=False)

if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""独立测试集 800 的 QA：配额、schema、与训练语料的隔离（重合/近重复）、长度分布。"""
import os, json, glob, re, collections, itertools, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
TS = os.path.join(HERE, "_tests")
CMAP = {"NN": ("negative", "normal"), "NA": ("negative", "attention"), "NU": ("negative", "urgent"),
        "ZN": ("neutral", "normal"), "ZA": ("neutral", "attention"), "ZU": ("neutral", "urgent"),
        "PN": ("positive", "normal"), "PA": ("positive", "attention")}
FCODES = ["recovery", "sarcasm", "slang", "hyperbole", "mixed", "implicit_risk", "positive_feedback"]

def norm(t): return re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff]+", "", t.lower())

def main():
    man = json.load(open(os.path.join(TS, "manifest.json"), encoding="utf-8"))
    rows = []
    for s in man["shards"]:
        fs = sorted(glob.glob(os.path.join(TS, s["id"] + ".part*.jsonl")))
        assert fs, s["id"]
        for fp in fs:
            for l in open(fp, encoding="utf-8-sig"):
                if l.strip(): rows.append((s, json.loads(l)))
    print("test rows:", len(rows))
    assert len(rows) == 800
    bad = 0; mism = []
    for s in man["shards"]:
        rr = [o for ss, o in rows if ss["id"] == s["id"]]
        cc = collections.Counter((o["sentiment"], o["emergency"]) for o in rr)
        fc = collections.Counter(x for o in rr for x in o.get("features", []))
        ok = len(rr) == s["count"] and all(cc[CMAP[cb]] == v for cb, v in s["combos"].items()) and all(fc.get(f, 0) == v for f, v in s["features"].items()) and all(o["category"] == s["category"] for o in rr)
        if not ok: mism.append((s["id"], len(rr), dict(cc), dict(fc)))
        for o in rr:
            if set(o) != {"text", "category", "sentiment", "emergency", "features"}: bad += 1
    print("schema bad:", bad, "quota mismatches:", len(mism)); [print(m) for m in mism[:5]]
    texts = [o["text"].strip() for _, o in rows]
    print("sentiment:", dict(collections.Counter(o["sentiment"] for _, o in rows)))
    print("emergency:", dict(collections.Counter(o["emergency"] for _, o in rows)))
    print("features:", {f: sum(1 for _, o in rows if f in o.get("features", [])) for f in FCODES})
    lens = [len(t) for t in texts]
    print("len min/max/avg/median:", min(lens), max(lens), round(sum(lens)/len(lens),1), statistics.median(lens))
    # training corpus: original 10400 + expansion 3000
    train = []
    for l in open(os.path.join(HERE, "..", "类校园语料10000", "类校园语料10000.jsonl"), encoding="utf-8"):
        if l.strip(): train.append(json.loads(l)["text"])
    for f in glob.glob(os.path.join(HERE, "_expand3000", "E*.part*.jsonl")):
        for l in open(f, encoding="utf-8-sig"):
            if l.strip(): train.append(json.loads(l)["text"])
    print("train texts:", len(train))
    tn = set(norm(t) for t in train)
    ov = [t for t in texts if norm(t) in tn]
    print("exact normalized overlap with train:", len(ov)); print(ov[:5])
    # near-dup 3gram vs train (index)
    tnc = [norm(t) for t in train]
    tng = [set(s[i:i+3] for i in range(len(s)-2)) for s in tnc]
    inv = collections.defaultdict(list)
    for i, gs in enumerate(tng):
        for g in gs:
            if len(inv[g]) < 200: inv[g].append(i)
    nts = [norm(t) for t in texts]
    nng = [set(s[i:i+3] for i in range(len(s)-2)) for s in nts]
    cross = []
    for i, gs in enumerate(nng):
        cand = set()
        for g in gs:
            for j in inv.get(g, []): cand.add(j)
        for j in cand:
            inter = len(gs & tng[j]); un = len(gs | tng[j])
            if un and inter/un >= 0.6: cross.append((round(inter/un,3), texts[i][:40], train[j][:40]))
    cross.sort(reverse=True)
    print("near >=0.6 vs train:", len(cross)); [print("  ", x) for x in cross[:15]]
    # duplicate inside test
    c = collections.Counter(nts); print("exact dup inside test:", [(k,v) for k,v in c.items() if v>1][:10])
    print("http/www:", sum(1 for t in texts if "http" in t or "www." in t), "phone:", sum(1 for t in texts if re.search(r"1[3-9]\d{9}", t)))
    json.dump({"total": len(rows), "quota_mismatch": len(mism), "schema_bad": bad, "overlap": len(ov), "cross_near_ge_0.6": len(cross)},
              open(os.path.join(HERE, "_qa_test_report.json"), "w", encoding="utf-8"), ensure_ascii=False)

if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""类校园语料13400 扩充 3000 条全量 QA。"""
import os, json, glob, re, collections, itertools, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.join(HERE, "_expand3000")
ORIG = os.path.join(HERE, "..", "类校园语料10000", "类校园语料10000.jsonl")
CMAP = {"NN": ("negative", "normal"), "NA": ("negative", "attention"), "NU": ("negative", "urgent"),
        "ZN": ("neutral", "normal"), "ZA": ("neutral", "attention"), "ZU": ("neutral", "urgent"),
        "PN": ("positive", "normal"), "PA": ("positive", "attention")}
FCODES = ["recovery", "sarcasm", "slang", "hyperbole", "mixed", "implicit_risk", "positive_feedback"]

def norm(t): return re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff]+", "", t.lower())

def main():
    man = json.load(open(os.path.join(EX, "manifest.json"), encoding="utf-8"))
    rows = []; missing = []; problems = []
    for s in man["shards"]:
        fs = sorted(glob.glob(os.path.join(EX, s["id"] + ".part*.jsonl")))
        if not fs: missing.append(s["id"]); continue
        before = len(rows)
        for fp in fs:
            for i, l in enumerate(open(fp, encoding="utf-8-sig"), 1):
                if l.strip():
                    try: o = json.loads(l)
                    except Exception as e: problems.append((fp, i, str(e)[:80])); continue
                    rows.append((s, o))
    print("loaded", len(rows), "missing", missing, "json problems", len(problems))

    # schema
    bad = []
    for s, o in rows:
        if set(o) != {"text", "category", "sentiment", "emergency", "features"}: bad.append((s["id"], "keys", list(o)))
        if o.get("category") != s["category"]: bad.append((s["id"], "cat", o.get("category")))
        if not isinstance(o.get("features"), list) or any(f not in FCODES for f in o.get("features", [])): bad.append((s["id"], "feat", o.get("features")))
    print("schema bad:", len(bad), bad[:5])

    # quota per shard
    mism = []
    for s in man["shards"]:
        rr = [o for ss, o in rows if ss["id"] == s["id"]]
        cc = collections.Counter((o["sentiment"], o["emergency"]) for o in rr)
        fc = collections.Counter(f for o in rr for f in o.get("features", []))
        ok = len(rr) == s["count"] and all(cc[CMAP[cb]] == v for cb, v in s["combos"].items()) and all(fc.get(f, 0) == v for f, v in s["features"].items())
        if not ok: mism.append((s["id"], len(rr), dict(cc), dict(fc)))
    print("quota mismatches:", len(mism))
    for m in mism[:10]: print("  ", m)

    texts = [o["text"].strip() for _, o in rows]
    lens = [len(t) for t in texts]
    print("len: min %d max %d avg %.1f median %s" % (min(lens), max(lens), sum(lens)/len(lens), statistics.median(lens)))
    print("len buckets:", collections.Counter("<=15" if x <= 15 else "16-35" if x <= 35 else "36-70" if x <= 70 else ">70" for x in lens))

    # overall counts
    print("overall sentiment:", dict(collections.Counter(o["sentiment"] for _, o in rows)))
    print("overall emergency:", dict(collections.Counter(o["emergency"] for _, o in rows)))
    print("overall category:", dict(collections.Counter(o["category"] for _, o in rows)))
    print("feature totals:", {f: sum(1 for _, o in rows if f in o.get("features", [])) for f in FCODES})

    # duplicates within and with old
    nc = [norm(t) for t in texts]
    c = collections.Counter(nc); dups = {k: v for k, v in c.items() if v > 1}
    print("within exact dup groups:", len(dups), "rows", sum(v-1 for v in dups.values()))
    old = [json.loads(l) for l in open(ORIG, encoding="utf-8") if l.strip()]
    old_nc = set(norm(x["text"]) for x in old); old_raw = set(x["text"] for x in old)
    ov = [t for t in texts if t in old_raw or norm(t) in old_nc]
    print("overlap with original 10400:", len(ov)); print(ov[:10])

    # near duplicates (3gram jaccard) within new + against old
    ng = [set(s[i:i+3] for i in range(len(s)-2)) for s in nc]
    inv = collections.defaultdict(list)
    for i, gs in enumerate(ng):
        for g in gs: inv[g].append(i)
    pairs = set()
    for g, ids in inv.items():
        if 1 < len(ids) <= 80:
            for a, b in itertools.combinations(ids, 2): pairs.add((a, b))
    near = sorted([(round(len(ng[a]&ng[b])/len(ng[a]|ng[b]),3), a, b, texts[a][:50], texts[b][:50]) for a,b in pairs if len(ng[a]&ng[b])/len(ng[a]|ng[b]) >= 0.6], reverse=True)
    print("within near >=0.6:", len(near)); [print("  ", x) for x in near[:15]]

    # across old corpus: use old normalized set vs new (candidate via exact only plus quick char-3gram blocking would be heavy; use tf-idf? do simple shingle inv for old 10400 + new)
    # build old ngrams index (cache) limited by hash set
    old_ng = [set(s[i:i+3] for i in range(len(s)-2)) for s in old_nc]
    oinv = collections.defaultdict(list)
    for i, gs in enumerate(old_ng):
        for g in gs:
            if len(oinv[g]) < 200: oinv[g].append(i)
    cross_near = []
    for i, gs in enumerate(ng):
        cand = set()
        for g in gs:
            for j in oinv.get(g, []): cand.add(j)
        for j in cand:
            inter = len(gs & old_ng[j]); un = len(gs | old_ng[j])
            if un and inter/un >= 0.7: cross_near.append((round(inter/un,3), texts[i][:50], old[j]["text"][:50]))
    print("cross near >=0.7:", len(cross_near)); [print("  ", x) for x in cross_near[:10]]

    # template signals
    pref4 = collections.Counter(t[:4] for t in texts); suff4 = collections.Counter(t[-4:] for t in texts)
    four = collections.Counter()
    for s in nc:
        for g in set(s[i:i+4] for i in range(len(s)-3)): four[g] += 1
    print("top prefix4:", pref4.most_common(12)); print("top suffix4:", suff4.most_common(8)); print("top 4gram:", four.most_common(12))

    # suspicious
    print("http/www:", sum(1 for t in texts if "http" in t or "www." in t), "phone:", sum(1 for t in texts if re.search(r"1[3-9]\d{9}", t)), "id:", sum(1 for t in texts if re.search(r"\d{17}[\dXx]", t)), "newline:", sum(1 for t in texts if "\n" in t or "\r" in t))

    # label sanity (expected by user table: neutral attention/urgent, positive attention allowed)
    print("emg!=normal & sent!=negative: ", sum(1 for _, o in rows if o["emergency"] != "normal" and o["sentiment"] != "negative"))
    print("positive&attention:", sum(1 for _, o in rows if o["sentiment"] == "positive" and o["emergency"] == "attention"))

    json.dump({"total": len(rows), "missing": missing, "schema_bad": len(bad), "quota_mismatch": len(mism)},
              open(os.path.join(HERE, "_qa_expansion_report.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("saved _qa_expansion_report.json")

if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""类校园语料10000 全量 QA + 合并。

检查：每 shard 配额、schema、去重/近重复（char-3gram Jaccard）、模板化信号、
长度分布、标签合理性、与现有语料的重合。

输出：_qa_report.json、类校园语料10000.jsonl
"""
import os, json, re, glob, collections, itertools

HERE = os.path.dirname(os.path.abspath(__file__))
SH = os.path.join(HERE, "_shards")
MAN = json.load(open(os.path.join(SH, "manifest.json"), encoding="utf-8"))
SENTS = ["negative", "neutral", "positive"]
EMGS = ["normal", "attention", "urgent"]

def norm(t):
    return re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff]+", "", t.lower())

def load_all():
    rows = []
    missing = []
    problems = []
    for s in MAN["shards"]:
        files = sorted(glob.glob(os.path.join(SH, s["id"] + ".part*.jsonl")))
        if not files:
            missing.append(s["id"]); continue
        got = 0
        for fp in files:
            with open(fp, encoding="utf-8-sig") as f:
                for ln, line in enumerate(f, 1):
                    if not line.strip():
                        continue
                    try:
                        o = json.loads(line)
                    except Exception as e:
                        problems.append({"shard": s["id"], "file": os.path.basename(fp), "line": ln, "error": str(e)[:120]})
                        continue
                    o["_shard"] = s["id"]; o["_file"] = os.path.basename(fp); o["_line"] = ln
                    rows.append(o); got += 1
        if got != s["count"]:
            problems.append({"shard": s["id"], "count_got": got, "expected": s["count"]})
    return rows, missing, problems

def main():
    rows, missing, problems = load_all()
    print("shards missing:", missing)
    print("rows loaded:", len(rows), "problems:", len(problems))
    for p in problems[:20]: print("  ", p)
    # schema check
    bad_schema = []
    for r in rows:
        extra = set(r) - {"text", "category", "sentiment", "emergency", "_shard", "_file", "_line"}
        ok = (isinstance(r.get("text"), str) and r.get("text").strip()
              and r.get("sentiment") in SENTS and r.get("emergency") in EMGS
              and isinstance(r.get("category"), str) and not extra)
        if not ok: bad_schema.append(r)
    print("bad_schema:", len(bad_schema))
    for r in bad_schema[:5]: print("  ", json.dumps(r, ensure_ascii=False)[:200])

    # per-shard quota check
    quota_mismatch = []
    by_shard = collections.defaultdict(list)
    for r in rows: by_shard[r["_shard"]].append(r)
    for s in MAN["shards"]:
        rr = by_shard.get(s["id"], [])
        sc = collections.Counter(x.get("sentiment") for x in rr)
        ec = collections.Counter(x.get("emergency") for x in rr)
        cc = collections.Counter(x.get("category") for x in rr)
        bad = (len(rr) != s["count"] or any(sc[k] != v for k, v in s["sentiment"].items())
               or any(ec[k] != v for k, v in s["emergency"].items())
               or (cc.get(s["category"], 0) != s["count"]))
        if bad:
            quota_mismatch.append({"shard": s["id"], "n": len(rr), "want_sent": s["sentiment"], "got": dict(sc),
                                   "want_emg": s["emergency"], "got_emg": dict(ec), "cats": dict(cc)})
    print("quota mismatch shards:", len(quota_mismatch))
    for q in quota_mismatch[:8]: print("  ", q)

    texts = [r["text"].strip() for r in rows]
    # length stats
    lens = [len(t) for t in texts]
    import statistics
    ld = {"min": min(lens), "max": max(lens), "avg": round(sum(lens)/len(lens), 1), "median": statistics.median(lens),
          "<=15": sum(1 for x in lens if x <= 15), "16-35": sum(1 for x in lens if 16 <= x <= 35),
          "36-70": sum(1 for x in lens if 36 <= x <= 70), ">70": sum(1 for x in lens if x > 70)}
    # exact duplicates
    nc = [norm(t) for t in texts]
    c = collections.Counter(nc)
    dups = [(k, v) for k, v in c.items() if v > 1]
    dup_rows = sum(v - 1 for k, v in dups)
    # near duplicates via char-3gram Jaccard
    ngrams = [set(s[i:i+3] for i in range(len(s)-2)) for s in nc]
    inv = collections.defaultdict(list)
    for i, gs in enumerate(ngrams):
        for g in gs: inv[g].append(i)
    pairs = set()
    for g, ids in inv.items():
        if len(ids) > 80:  # common ngram skip
            continue
        if len(ids) < 2: continue
        for a, b in itertools.combinations(ids, 2):
            pairs.add((a, b) if a < b else (b, a))
    near = []
    for a, b in pairs:
        if nc[a] == nc[b]: continue
        inter = len(ngrams[a] & ngrams[b]); union = len(ngrams[a] | ngrams[b])
        j = inter / union if union else 0
        if j >= 0.72:
            near.append((round(j, 3), a, b, texts[a][:50], texts[b][:50]))
    near.sort(reverse=True)
    print("exact dup groups:", len(dups), "dup rows:", dup_rows, "near pairs>=0.72:", len(near))
    for x in near[:10]: print("  ", x)

    # template signals
    pref = collections.Counter(t[:4] for t in texts)
    suff = collections.Counter(t[-4:] for t in texts)
    starts = collections.Counter(t[:2] for t in texts)
    four = collections.Counter()
    for s in nc:
        for g in set(s[i:i+4] for i in range(len(s)-3)): four[g] += 1
    print("top prefixes:", pref.most_common(12))
    print("top suffixes:", suff.most_common(8))
    print("top 4gram:", four.most_common(12))

    # label sanity
    violations = {"emg_nonneg_sent": 0, "pos_with_attention": 0}
    for r in rows:
        if r["emergency"] != "normal" and r["sentiment"] != "negative": violations["emg_nonneg_sent"] += 1
        if r["sentiment"] == "positive" and r["emergency"] != "normal": violations["pos_with_attention"] += 1
    print("label violations:", violations)

    over_em = collections.Counter(r["emergency"] for r in rows)
    over_se = collections.Counter(r["sentiment"] for r in rows)
    over_cat = collections.Counter(r["category"] for r in rows)
    print("overall:", len(rows), dict(over_se), dict(over_em), dict(over_cat))

    report = {
        "total_rows": len(rows), "missing_shards": missing, "problems": problems[:50],
        "bad_schema": len(bad_schema), "quota_mismatch": quota_mismatch,
        "sentiment": dict(over_se), "emergency": dict(over_em), "category": dict(over_cat),
        "length": ld, "exact_dup_groups": len(dups), "dup_rows": dup_rows,
        "near_pairs": len(near), "near_examples": near[:30],
        "top_prefix4": pref.most_common(20), "top_suffix4": suff.most_common(12),
        "top_4gram": four.most_common(20), "label_violations": violations,
    }
    with open(os.path.join(HERE, "_qa_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("report saved")

if __name__ == "__main__":
    main()

"""排名融合。相同分数共享名次，缺席的检索器不贡献分数。"""
def reciprocal_scores(semantic, lexical, k=60):
    scores = {}
    for hits, weight in ((semantic, .75), (lexical, .25)):
        last = None
        for rank, (doc, score) in enumerate(sorted(hits.items(), key=lambda pair: -pair[1]), 1):
            if score != last:
                position = rank
            last = score
            scores[doc] = scores.get(doc, 0.) + weight * (k + 1) / (k + position)
    return scores

W_SEMANTIC, W_BM25, W_FRESH = .55, .35, .10


def rank_hits(docs, sem_hits, bm25_hits, mode, query, top_k, snippet, now):
    # union
    candidates = set(sem_hits) if mode == "vector" else set(sem_hits) | set(bm25_hits)
    if not candidates:
        return []

    # 归一化：semantic 用原始 cosine（normalize 后内积，clamp [0,1]），
    # 不用 min-max——min-max 会把 union 内相对最高的不相关噪声放大到 1.0
    # bm25 用候选内 min-max（BM25 分数无界，需相对归一）
    bm25_vals = [bm25_hits.get(i, 0.0) for i in candidates]
    bm25_min, bm25_max = min(bm25_vals), max(bm25_vals)

    def _norm(v, lo, hi):
        if hi <= lo:
            return 1.0 if hi > 0 else 0.0
        return (v - lo) / (hi - lo)

    rrf = reciprocal_scores(sem_hits, bm25_hits) if mode == "rrf" else {}
    results = []
    for i in sorted(candidates):
        d = docs[i]
        sem_norm = max(0.0, sem_hits.get(i, 0.0))  # 原始 cosine ∈ [0,1]
        bm25_norm = _norm(bm25_hits[i], bm25_min, bm25_max) if i in bm25_hits else 0.0
        age_days = max(0.0, (now - d["created_ts"]) / 86400.0)
        fresh = 1.0 / (1.0 + age_days * 0.1)
        final = rrf[i] if mode == "rrf" else W_SEMANTIC * sem_norm + W_BM25 * bm25_norm + W_FRESH * fresh
        if mode == "vector":
            final = sem_hits[i]
        results.append({
            "post_id": d["post_id"],
            "title": d["title"],
            "category": d["category"],
            "content": d["content"],
            "snippet": snippet(d["title"] + " " + d["content"], query),
            "created_at": d["created_at"],
            "comment_count": d["comment_count"],
            "semantic_score": round(sem_norm, 4),
            "bm25_score": round(bm25_norm, 4),
            "freshness": round(fresh, 4),
            "score": round(final, 4),
        })
    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:top_k]

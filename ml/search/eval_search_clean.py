# -*- coding: utf-8 -*-
"""Search v1 干净验收集评估：BM25 / Vector / Hybrid 对比。

指标：Precision@5、Recall@10、NDCG@5。
ground truth = 各 query 对应的 topic 帖子（search_eval_queries.jsonl 的 relevant）。
"""
import os, sys, io, json, math
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
from search_engine import SearchEngine

EVAL = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "data", "search", "eval"))

def load():
    posts = [json.loads(l) for l in open(os.path.join(EVAL, "search_eval_posts.jsonl"), encoding="utf-8") if l.strip()]
    queries = [json.loads(l) for l in open(os.path.join(EVAL, "search_eval_queries.jsonl"), encoding="utf-8") if l.strip()]
    return posts, queries

def p_at_k(ranked, rel, k):
    top = ranked[:k]
    return sum(1 for x in top if x in rel) / k

def recall_at_k(ranked, rel, k):
    top = ranked[:k]
    if not rel:
        return 0.0
    return sum(1 for x in top if x in rel) / len(rel)

def ndcg_at_k(ranked, rel, k):
    top = ranked[:k]
    dcg = sum((1 / math.log2(i + 2)) for i, x in enumerate(top) if x in rel)
    ideal_count = min(k, len(rel))
    idcg = sum((1 / math.log2(i + 2)) for i in range(ideal_count))
    return dcg / idcg if idcg > 0 else 0.0

def run_method(engine, q, method, k=10):
    if method == "hybrid":
        return [it["post_id"] for it in engine.search(q, top_k=k)]
    elif method == "bm25":
        return [it["post_id"] for it in engine.search_bm25_only(q, top_k=k)]
    else:
        return [it["post_id"] for it in engine.search_vector_only(q, top_k=k)]

def main():
    posts, queries = load()
    engine = SearchEngine()
    engine.build_from_docs(posts)
    print(f"构建索引：{len(posts)} 帖，{len(queries)} 查询\n")

    agg = {m: {"p5": [], "r10": [], "ndcg5": []} for m in ["bm25", "vector", "hybrid"]}
    lines = []
    for qr in queries:
        q = qr["query"]
        rel = set(qr["relevant"])
        for m in agg:
            ranked = run_method(engine, q, m)
            agg[m]["p5"].append(p_at_k(ranked, rel, 5))
            agg[m]["r10"].append(recall_at_k(ranked, rel, 10))
            agg[m]["ndcg5"].append(ndcg_at_k(ranked, rel, 5))

    print(f"{'Method':<8} {'P@5':<8} {'Recall@10':<11} {'NDCG@5':<8}")
    print("-" * 38)
    res = {}
    for m in ["bm25", "vector", "hybrid"]:
        p5 = sum(agg[m]["p5"]) / len(agg[m]["p5"])
        r10 = sum(agg[m]["r10"]) / len(agg[m]["r10"])
        nd = sum(agg[m]["ndcg5"]) / len(agg[m]["ndcg5"])
        res[m] = (p5, r10, nd)
        print(f"{m:<8} {p5:<8.4f} {r10:<11.4f} {nd:<8.4f}")
        lines.append(f"{m:<8} {p5:.4f} {r10:.4f} {nd:.4f}")

    # 写入结果
    OUT = os.path.join(EVAL, "clean_eval_result.txt")
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("Search v1 干净验收：BM25 / Vector / Hybrid\n")
        f.write(f"帖子 {len(posts)}，查询 {len(queries)}\n")
        f.write(f"{'Method':<8} {'P@5':<8} {'Recall@10':<11} {'NDCG@5':<8}\n")
        for m in ["bm25", "vector", "hybrid"]:
            f.write(f"{m:<8} {res[m][0]:.4f} {res[m][1]:.4f} {res[m][2]:.4f}\n")
    print("\nwritten:", OUT)

if __name__ == "__main__":
    main()

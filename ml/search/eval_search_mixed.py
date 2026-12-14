# -*- coding: utf-8 -*-
"""Search v2 Mixed 验收：Semantic(31) + Exact(25) 查询，BM25/Vector/Hybrid 对比。

指标：Precision@5、Recall@10、NDCG@5，按 Query Type(Semantic/Exact/Overall) 分组。
Exact 查询为关键词/实体密集表述，ground truth 指向现有 corpus 对应 topic 帖。
"""
import os, json, math


EVAL = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "data", "search", "eval"))

# 25 条精确/实体型查询 -> 相关 topic（topic 名与 eval_data/posts 一致）
EXACT = [
    ("联想笔记本 i5 二手 出售", ["二手笔记本"]),
    ("闲置 iPhone 想卖掉", ["闲置手机"]),
    ("排位 连败 掉段 心态", ["排位连败"]),
    ("宿舍 空调 坏了 报修 后勤", ["宿舍设施报修"]),
    ("电脑 蓝屏 黑屏 开不了机", ["电脑故障求助"]),
    ("换季 感冒 流鼻涕 吃药", ["换季感冒"]),
    ("晨跑 五公里 找搭子", ["跑步搭子"]),
    ("打羽毛球 约球 场地", ["羽毛球搭子"]),
    ("健身卡 撸铁 求搭子", ["健身搭子"]),
    ("校园卡 丢了 找回", ["校园卡丢失"]),
    ("寝室 灯管 门锁 坏了", ["宿舍设施报修"]),
    ("笔记本 键盘 进水 失灵", ["电脑故障求助"]),
    ("毕业论文 导师 打回 重写", ["论文被打回"]),
    ("考研 复试 调剂 没上岸", ["考研失利"]),
    ("外卖 拼单 满减 优惠", ["食堂拼单"]),
    ("周末 电影 找伴一起看", ["一起看电影"]),
    ("手机 备用机 便宜 转手", ["闲置手机"]),
    ("简历 HR 刷掉 投递", ["简历被刷"]),
    ("offer 录用 纠结 选择", ["offer选择纠结"]),
    ("宿舍 室友 吵 睡不好", ["宿舍吵闹"]),
    ("图书馆 丢 钱包 证件", ["图书馆丢钱包"]),
    ("实习 面试 暑期 简历", ["实习求职"]),
    ("想家 爸妈 打电话", ["想念家人"]),
    ("转专业 申请 流程 纠结", ["转专业迷茫"]),
    ("考公 笔试 面试 落榜", ["考公失利"]),
]

def load():
    posts = [json.loads(l) for l in open(os.path.join(EVAL, "search_eval_posts.jsonl"), encoding="utf-8") if l.strip()]
    sem_queries = [json.loads(l) for l in open(os.path.join(EVAL, "search_eval_queries.jsonl"), encoding="utf-8") if l.strip()]
    return posts, sem_queries

def p_at_k(ranked, rel, k):
    return sum(1 for x in ranked[:k] if x in rel) / k

def recall_at_k(ranked, rel, k):
    if not rel:
        return 0.0
    return sum(1 for x in ranked[:k] if x in rel) / len(rel)

def ndcg_at_k(ranked, rel, k):
    dcg = sum((1 / math.log2(i + 2)) for i, x in enumerate(ranked[:k]) if x in rel)
    ic = min(k, len(rel))
    idcg = sum((1 / math.log2(i + 2)) for i in range(ic))
    return dcg / idcg if idcg > 0 else 0.0

def run(engine, q, method, k):
    if method in ("hybrid", "rrf"):
        return [it["post_id"] for it in engine.search(q, top_k=k, mode=method)]
    if method == "bm25":
        return [it["post_id"] for it in engine.search_bm25_only(q, top_k=k)]
    return [it["post_id"] for it in engine.search_vector_only(q, top_k=k)]

def build_queries(posts, sem):
    # topic -> post_ids
    topic_ids = {}
    for p in posts:
        topic_ids.setdefault(p["topic"], []).append(p["post_id"])

    # 查询：semantic + exact
    queries = [{"text": q["query"], "type": "semantic", "rel": set(q["relevant"])} for q in sem]
    for text, topics in EXACT:
        rel = set()
        for tp in topics:
            rel |= set(topic_ids.get(tp, []))
        if rel:
            queries.append({"text": text, "type": "exact", "rel": rel})

    return queries


def main():
    if __package__:
        from .search_engine import SearchEngine
    else:
        from search_engine import SearchEngine
    posts, sem = load()
    queries = build_queries(posts, sem)
    engine = SearchEngine()
    engine.build_from_docs(posts)
    print(f"corpus {len(posts)} 帖，查询 {len(queries)}（semantic {sum(1 for q in queries if q['type']=='semantic')} / exact {sum(1 for q in queries if q['type']=='exact')}）\n")

    body = evaluate(queries, lambda q,m: run(engine,q,m,10))
    print(body)
    with open(os.path.join(EVAL, "mixed_eval_v2_result.txt"), "w", encoding="utf-8") as f:
        f.write(body)


def evaluate(queries, retrieve):
    METHODS = ["bm25", "vector", "hybrid", "rrf"]
    def stats(qlist):
        out = {m: {"p5": 0.0, "r10": 0.0, "nd": 0.0, "n": 0} for m in METHODS}
        for q in qlist:
            for m in METHODS:
                ranked = retrieve(q["text"],m)
                s = out[m]
                s["p5"] += p_at_k(ranked, q["rel"], 5)
                s["r10"] += recall_at_k(ranked, q["rel"], 10)
                s["nd"] += ndcg_at_k(ranked, q["rel"], 5)
                s["n"] += 1
        return {m: {k: (v / out[m]["n"] if out[m]["n"] else 0) for k, v in out[m].items() if k != "n"} for m in METHODS}

    groups = {"Semantic": [q for q in queries if q["type"] == "semantic"],
              "Exact": [q for q in queries if q["type"] == "exact"],
              "Overall": queries}

    lines = []
    for gname, qlist in groups.items():
        res = stats(qlist)
        lines.append(f"\n### {gname} (n={len(qlist)})")
        lines.append(f"{'Method':<8} {'P@5':<8} {'Recall@10':<11} {'NDCG@5':<8}")
        lines.append("-" * 36)
        for m in METHODS:
            lines.append(f"{m:<8} {res[m]['p5']:.4f} {res[m]['r10']:.4f} {res[m]['nd']:.4f}")
    return "\n".join(lines)

if __name__ == "__main__":
    main()

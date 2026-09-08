# -*- coding: utf-8 -*-
"""生成 Search v1 验收数据集：
  ml/data/search/eval/search_eval_posts.jsonl     干净帖子（30 topic × 5 = 150，去重、自然）
  ml/data/search/eval/search_eval_queries.jsonl   30 条查询 + ground-truth 相关 post_ids
所有帖子 created_ts 相同 → freshness 相同，纯测检索质量（不测时间排序）。
"""
import os, json, time
from eval_data import TOPICS

BASE_TS = time.time() - 86400 * 30  # 30 天前，统一

OUT_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "data", "search", "eval"))
os.makedirs(OUT_DIR, exist_ok=True)

posts = []
queries = []
pid = 1
seen = set()
for t in TOPICS:
    rel_ids = []
    for text in t["texts"]:
        if text in seen:
            continue
        seen.add(text)
        posts.append({
            "post_id": pid, "topic": t["topic"], "category": t["category"],
            "title": "", "content": text,
            "created_ts": BASE_TS,
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(BASE_TS)),
            "comment_count": 0,
        })
        rel_ids.append(pid)
        pid += 1
    queries.append({"query": t["q"], "topic": t["topic"], "category": t["category"],
                    "relevant": rel_ids})

with open(os.path.join(OUT_DIR, "search_eval_posts.jsonl"), "w", encoding="utf-8") as f:
    for p in posts:
        f.write(json.dumps(p, ensure_ascii=False) + "\n")
with open(os.path.join(OUT_DIR, "search_eval_queries.jsonl"), "w", encoding="utf-8") as f:
    for q in queries:
        f.write(json.dumps(q, ensure_ascii=False) + "\n")

print(f"posts: {len(posts)}, queries: {len(queries)}")
from collections import Counter
print("板块分布:", dict(Counter(p['category'] for p in posts)))

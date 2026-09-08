# -*- coding: utf-8 -*-
"""Hybrid Search v1 验收（纯 HTTP 调 5054，不重复加载 text2vec 模型）。

30 真实查询 Hybrid Top5 + BM25/Vector/Hybrid 三对比，生成验收报告。
相关性用标题/摘要关键词命中近似（人工复核用报告中的标题+snippet）。
"""
import os, sys, io, requests, jieba
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

BASE = "http://127.0.0.1:5054"

def call(path, q, top_k=None):
    body = {"q": q}
    if top_k:
        body["top_k"] = top_k
    r = requests.post(f"{BASE}{path}", json=body, timeout=30)
    return (r.json().get("data") or {}).get("items") or []

QUERIES = [
    "考研失败怎么办", "和对象冷战", "校园卡丢了", "找羽毛球搭子", "二手显示器",
    "最近很焦虑", "毕业论文被打回", "宿舍太吵", "找实习", "游戏排位连跪",
    "失恋了很难过", "挂科了怎么办", "有没有人一起跑步", "笔记本出售", "和室友吵架",
    "面试被刷", "offer 收到了", "想转专业", "毕业论文改不出来", "一起吃饭",
    "电脑坏了怎么办", "感冒了", "想找人聊天", "考试压力大", "丢钱包了",
    "招聘信息", "情绪很低落", "想表白", "求职简历", "被导师批评了",
]

def rel(post, q):
    text = post.get("title", "") + " " + (post.get("snippet") or "")
    tokens = [w for w in jieba.lcut(q) if len(w) >= 2]
    return any(w in text for w in tokens)

lines = []
lines.append("# Hybrid Search v1 验收报告（Hybrid: BM25 + text2vec + FAISS）\n")
lines.append("- 融合：final = 0.55*semantic + 0.35*bm25 + 0.10*freshness")
lines.append("- 召回：BM25 Top50 + Vector Top50 → union → 归一化 → 排序\n")

lines.append("## 一、30 真实查询 Hybrid Top5\n")
hits = 0; checked = 0
for q in QUERIES:
    items = call("/search", q, 5)
    lines.append(f"\n### {q}")
    rel_n = 0
    for it in items:
        is_rel = rel(it, q)
        rel_n += int(is_rel)
        snip = (it.get("snippet") or "").replace("\n", " ")[:36]
        lines.append(f"- [{it.get('category')}] {it.get('title','')[:16]} "
                     f"score={it.get('score')} (bm25={it.get('bm25_score')} sem={it.get('semantic_score')}) "
                     f"{'✓' if is_rel else '✗'} | {snip}")
    hits += rel_n; checked += len(items)
    lines.append(f"  → Precision@{len(items)}={rel_n}/{len(items)}")
lines.append(f"\n**近似 Precision@Top5 平均：{hits}/{checked} = {hits/checked*100:.1f}%**"
             f"（按查询分词命中标题/摘要近似，供人工复核参考）\n")

COMPARE = ["考研失败怎么办", "校园卡丢了", "二手显示器", "最近很焦虑", "找羽毛球搭子",
           "和对象冷战", "毕业论文被打回", "想表白", "考试压力大", "丢钱包了"]
lines.append("\n## 二、BM25 / Vector / Hybrid 对比（Top3）\n")
for q in COMPARE:
    bm = call("/search/bm25", q, 3)
    vec = call("/search/vector", q, 3)
    hy = call("/search", q, 3)
    def fmt(items):
        return "；".join(f"{x.get('title','')[:12]}({x.get('score')})" for x in items) or "空"
    lines.append(f"### {q}")
    lines.append(f"- **BM25**：{fmt(bm)}")
    lines.append(f"- **Vector**：{fmt(vec)}")
    lines.append(f"- **Hybrid**：{fmt(hy)}\n")

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "search", "acceptance_report.md")
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
print("report written:", OUT)
print(f"\n近似 Precision@Top5: {hits}/{checked} = {hits/checked*100:.1f}%")

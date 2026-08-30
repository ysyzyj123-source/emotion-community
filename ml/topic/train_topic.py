# -*- coding: utf-8 -*-
"""严格训练搜索用 LDA(11板块, 生活兜底)。
关键改进: 剔除跨板块通用词, 让每个板块的词聚集到独立主题。
判断: 最高主题概率 < 0.35 -> 生活兜底。
"""
import os, json
import jieba
from collections import defaultdict
from gensim import corpora
from gensim.models import LdaModel

BASE = os.path.join(os.path.dirname(__file__), "..")
CORPUS = os.path.join(BASE, "data", "topic", "search_corpus.jsonl")
OUT_DIR = os.path.join(BASE, "data", "models", "topic_lda")
os.makedirs(OUT_DIR, exist_ok=True)

TRAIN_TOPICS = ["学业", "恋爱", "求职", "游戏", "家庭", "心理", "求助", "找搭子", "失物招领", "市场", "闲聊"]
FALLBACK = "生活"
THRESHOLD = 0.35

STOPWORDS = set(
    "的 了 是 在 和 我 你 他 她 它 也 都 就 很 要 会 能 不 有 好 想 这 那 怎么 什么 一个 今天 晚上 感觉 觉得 吗 啊 呀 吧 一下 一起 知道 有个 遇到 有人 这事 状态 不到 好差 太低 怎么".split()
)


def tokenize(text):
    return [w for w in jieba.lcut(text) if w.strip() and w not in STOPWORDS and len(w) > 1]


def main():
    rows = [json.loads(l) for l in open(CORPUS, encoding='utf-8') if l.strip()]
    # 去重(相同句子去重, 保证多样)
    seen = set()
    uniq = []
    for r in rows:
        if r["text"] not in seen:
            seen.add(r["text"])
            uniq.append(r)
    rows = uniq
    print(f"语料去重后 {len(rows)} 条")

    tokenized = [tokenize(r["text"]) for r in rows]
    tokenized = [t for t in tokenized if len(t) > 1]
    dictionary = corpora.Dictionary(tokenized)
    dictionary.filter_extremes(no_below=2, no_above=0.4)
    corpus = [dictionary.doc2bow(t) for t in tokenized]
    print(f"词典 {len(dictionary)}, 词袋 {len(corpus)}")

    # 每板块文档 - 用该板块真实句子, 使 LDA 学到各主题独特词
    lda = LdaModel(corpus, num_topics=len(TRAIN_TOPICS), id2word=dictionary,
                   passes=40, random_state=42)
    lda.save(os.path.join(OUT_DIR, "lda.model"))
    dictionary.save(os.path.join(OUT_DIR, "dictionary"))

    # 校准: 每个板块的真实句子 -> 各主题概率平均值; 板块分配给得分最高的未占用主题
    topic_scores = defaultdict(float)
    for r in rows:
        cat = r["topic"]
        bow = dictionary.doc2bow(tokenize(r["text"]))
        if not bow:
            continue
        for tid, p in lda[bow]:
            topic_scores[(int(tid), cat)] += p
    topic_to_cat = {}
    used = set()
    for cat in TRAIN_TOPICS:
        s = [(topic_scores.get((t, cat), 0), t) for t in range(len(TRAIN_TOPICS)) if t not in used]
        s.sort(reverse=True)
        if s:
            topic_to_cat[s[0][1]] = cat
            used.add(s[0][1])
    for t in range(len(TRAIN_TOPICS)):
        if t not in topic_to_cat:
            topic_to_cat[t] = FALLBACK

    with open(os.path.join(OUT_DIR, "topic_map.json"), "w", encoding="utf-8") as f:
        json.dump({"num_topics": len(TRAIN_TOPICS), "topic_to_cat": topic_to_cat,
                   "train_topics": TRAIN_TOPICS, "fallback": FALLBACK,
                   "threshold": THRESHOLD}, f, ensure_ascii=False)
    print("=== 映射确认 ===")
    for t in range(len(TRAIN_TOPICS)):
        print(f"主题{t} -> {topic_to_cat[t]}")
    print("保存完成")


if __name__ == "__main__":
    main()

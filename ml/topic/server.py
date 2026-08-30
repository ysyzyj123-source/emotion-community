"""话题分流/搜索 推理服务（真 LDA 主题模型 + 阈值兜底生活）。

独立部署，监听 5052 端口。
接口: POST /predict body {"text": "..."}
返回: {"topic_label": 板块名, "category": 板块名, "prob": 最高主题概率, "topic_dist": {...}}

判断：文本 jieba 分词 -> LDA 词袋 -> 最高主题对应板块；若最高概率 < 阈值(0.35) -> 归兜底"生活"。
"""
import os
import sys
import json

import jieba
from gensim import corpora
from gensim.models import LdaModel
from flask import Flask, request, jsonify

BASE = os.path.join(os.path.dirname(__file__), "..")
MODEL_DIR = os.path.join(BASE, "data", "models", "topic_lda")

app = Flask(__name__)
lda = None
dictionary = None
topic_to_cat = {}
fallback = "生活"
threshold = 0.35
num_topics = 11

STOPWORDS = set(
    "的 了 是 在 和 我 你 他 她 它 也 都 就 很 要 会 能 不 有 好 想 这 那 怎么 什么 一个 今天 晚上 感觉 觉得 吗 啊 呀 吧".split()
)


def load():
    global lda, dictionary, topic_to_cat, fallback, threshold, num_topics
    lda = LdaModel.load(os.path.join(MODEL_DIR, "lda.model"))
    dictionary = corpora.Dictionary.load(os.path.join(MODEL_DIR, "dictionary"))
    with open(os.path.join(MODEL_DIR, "topic_map.json"), encoding="utf-8") as f:
        meta = json.load(f)
    num_topics = meta.get("num_topics", 11)
    topic_to_cat = {int(k): v for k, v in meta.get("topic_to_cat", {}).items()}
    fallback = meta.get("fallback", "生活")
    threshold = meta.get("threshold", 0.35)
    print(f"LDA 已加载: {num_topics} 主题, 阈值 {threshold}, 兜底 {fallback}")


def tokenize(text):
    return [w for w in jieba.lcut(text) if w.strip() and w not in STOPWORDS and len(w) > 1]


@app.post("/predict")
def predict():
    data = request.get_json() or {}
    text = (data.get("text") or "").strip()
    if not text:
        return jsonify({"error": "text is empty"}), 400

    tokens = tokenize(text)
    bow = dictionary.doc2bow(tokens)
    if not bow:
        return jsonify({"topic_label": fallback, "category": fallback, "prob": 0.0, "topic_dist": {}})

    dist = lda[bow]
    dist = sorted(dist, key=lambda x: -x[1])
    top_topic, top_prob = dist[0]
    # 最高概率低于阈值 -> 兜底生活
    if top_prob < threshold:
        category = fallback
    else:
        category = topic_to_cat.get(int(top_topic), fallback)
    topic_dist = {str(t): float(round(p, 4)) for t, p in dist}
    return jsonify({
        "topic_label": category,
        "category": category,
        "prob": round(float(top_prob), 4),
        "topic_dist": topic_dist,
    })


if __name__ == "__main__":
    load()
    app.run(host="0.0.0.0", port=5052, debug=False)

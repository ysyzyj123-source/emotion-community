"""话题分流推理服务（LDA V2：K=11 + 业务规则 + Future Fusion 预留）。

独立部署，监听 5052 端口。
接口: POST /predict body {"text": "..."}
返回: LDA evidence + 业务规则候选 + future fusion 预留。

注意：
- 低置信度 NOT == 生活。legacy 0.35 兜底仅标记 deprecated，待 Fusion 接入后删除。
- 业务规则(business_rules)只输出候选，不覆盖最终分类。
"""
import os
import sys
import json

import jieba
from gensim import corpora
from gensim.models import LdaModel
from flask import Flask, request, jsonify

BASE = os.path.join(os.path.dirname(__file__), "..")
MODEL_DIR = os.path.join(BASE, "data", "models", "topic_lda_v2")
sys.path.insert(0, os.path.dirname(__file__))
from business_rules import detect_business

app = Flask(__name__)
lda = None
dictionary = None
topic_map = {}
model_version = "lda_v2_k11"
num_topics = 11
fallback = "生活"

STOPWORDS = set(
    "的 了 是 在 和 我 你 他 她 它 也 都 就 很 要 会 能 不 有 好 想 这 那 怎么 什么 一个 今天 晚上 感觉 觉得 吗 啊 呀 吧".split()
)

# TODO v2 fusion: legacy fallback only. Low confidence does NOT semantically mean "生活".
LDA_LEGACY_FALLBACK_THRESHOLD = 0.35


def load():
    global lda, dictionary, topic_map, model_version, num_topics, fallback
    lda = LdaModel.load(os.path.join(MODEL_DIR, "lda.model"))
    dictionary = corpora.Dictionary.load(os.path.join(MODEL_DIR, "dictionary"))
    with open(os.path.join(MODEL_DIR, "topic_map.json"), encoding="utf-8") as f:
        topic_map = json.load(f)
    model_version = topic_map.get("model_version", "lda_v2_k11")
    num_topics = topic_map.get("num_topics", 11)
    fallback = topic_map.get("fallback_category", "生活")
    print(f"LDA V2 加载: {model_version}, {num_topics} 主题, 兜底 {fallback}")


def tokenize(text):
    return [w for w in jieba.lcut(text) if w.strip() and w not in STOPWORDS and len(w) > 1]


@app.post("/predict")
def predict():
    data = request.get_json() or {}
    text = (data.get("text") or "").strip()
    if not text:
        return jsonify({"error": "text is empty"}), 400

    # ---- 业务规则候选（不覆盖，只输出候选）----
    biz = detect_business(text)

    # ---- LDA ----
    tokens = tokenize(text)
    bow = dictionary.doc2bow(tokens)
    lda_evidence = None
    top_prob = 0.0
    if bow:
        dist = lda[bow]
        dist = sorted(dist, key=lambda x: -x[1])
        top_list = dist[:3]
        top_topic, top_prob = top_list[0]
        top2_prob = top_list[1][1] if len(top_list) > 1 else 0.0
        top1_top2_gap = round(float(top_prob) - float(top2_prob), 4)
        tinfo = topic_map.get("topics", {}).get(str(top_topic), {})
        lda_evidence = {
            "lda_topic_id": int(top_topic),
            "lda_primary_category": tinfo.get("primary_category", fallback),
            "lda_secondary_categories": tinfo.get("secondary_categories", []),
            "lda_prob": round(float(top_prob), 4),
            "lda_top2_prob": round(float(top2_prob), 4),
            "lda_top1_top2_gap": top1_top2_gap,
            "lda_mapping_confidence": tinfo.get("mapping_confidence", "low"),
            "lda_model_version": model_version,
        }

    # legacy 兜底（待 Fusion 删除）：低置信度时，历史逻辑归"生活"，标记 deprecated
    legacy_low = bool(bow and top_prob < LDA_LEGACY_FALLBACK_THRESHOLD)

    # 未来 Fusion 融合所需证据
    result = {
        "lda": lda_evidence,
        "business": biz,
        "legacy_low_confidence": legacy_low,
        "future_fusion_ready": True,
    }
    # 兼容层：旧调用方仍取 category（此处给 primary，仅作展示，最终由 fusion 决定）
    if lda_evidence:
        result["topic_label"] = lda_evidence["lda_primary_category"]
        result["category"] = lda_evidence["lda_primary_category"]
        result["prob"] = lda_evidence["lda_prob"]
    else:
        result["topic_label"] = fallback
        result["category"] = fallback
        result["prob"] = 0.0
    return jsonify(result)


if __name__ == "__main__":
    load()
    app.run(host="0.0.0.0", port=5052, debug=False)

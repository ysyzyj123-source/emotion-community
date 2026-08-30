"""话题路由推理服务（topic_fusion_v2_deepseek：Business Rule + LDA v2 K11 + Transformer Multi-K8 + DeepSeek 边界复核）。

独立部署，监听 5052 端口。
接口: POST /predict body {"text": "..."}
返回: Fusion v2 完整结果（final_category + semantic/lda/rule 证据 + uncertain + llm_recheck）。

架构：
帖子 → Business Rules + LDA v2 + text2vec/Multi-K8 → Fusion v2（规则优先/Semantic主导/LDA门控/uncertain）
     → semantic_gap<0.03 且非 strong rule → DeepSeek 边界复核 → 最终板块
"""
import os
import sys

BASE = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.dirname(__file__))

from flask import Flask, request, jsonify
from fusion_classifier import fusion_with_llm

app = Flask(__name__)
MODEL_VERSION = "topic_fusion_v2_deepseek"


@app.post("/predict")
def predict():
    data = request.get_json() or {}
    text = (data.get("text") or "").strip()
    if not text:
        return jsonify({"error": "text is empty"}), 400

    # Fusion v2 + DeepSeek（内部含规则/LDA/semantic/fusion/llm）
    res, llm_triggered = fusion_with_llm(text)
    res["model_version"] = MODEL_VERSION
    return jsonify(res)


def warmup():
    """启动时预加载本地模型资源（semantic 768 维 + centroid + LDA + rule），避免首请求超时。
    DeepSeek 是外部 API，按需调用，不预加载。"""
    import fusion_classifier as fc
    fc._load_semantic()   # text2vec + 96 centroids
    fc._load_lda()        # LDA v2 K11 + dictionary
    print("[Topic] warmup OK: semantic/centroid/LDA/rule loaded")


if __name__ == "__main__":
    warmup()
    print("[Topic] topic_fusion_v2_deepseek service ready on 5052")
    app.run(host="0.0.0.0", port=5052, debug=False)

"""话题路由推理服务（topic_fusion_v3_human_lr：Business Rule + LDA v2 K11 降权辅助 + 人工数据集训练
LogisticRegression Semantic + DeepSeek 两级门控边界复核）。

独立部署，监听 5052 端口。
接口: POST /predict body {"text": "..."}
返回: Fusion v3 完整结果（final_category + semantic/lda/rule 证据 + uncertain + llm_recheck）。

架构：
帖子 → Business Strong Rules + Human LR Semantic（主导）→ LDA 降权辅助 → DeepSeek 两级门控边界复核 → 最终板块
已冻结：topic_semantic_v2_human_lr + topic_fusion_v3_human_lr（Gold Test 起不再围绕 Dev 调参）
"""
import os
import sys

BASE = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.dirname(__file__))

from flask import Flask, request, jsonify
from fusion_classifier import fusion_with_llm

app = Flask(__name__)
MODEL_VERSION = "topic_fusion_v3_human_lr"


@app.post("/predict")
def predict():
    data = request.get_json() or {}
    text = (data.get("text") or "").strip()
    if not text:
        return jsonify({"error": "text is empty"}), 400

    # Fusion v3 + DeepSeek（内部含规则/LDA/semantic/fusion/llm 两级门控）
    res, llm_triggered = fusion_with_llm(text)
    res["model_version"] = MODEL_VERSION
    return jsonify(res)


def warmup():
    """启动时预加载本地模型资源（semantic 768 维 + centroid + LDA + rule），避免首请求超时。
    DeepSeek 是外部 API，按需调用，不预加载。"""
    import fusion_classifier as fc
    fc._load_semantic()   # text2vec + LR（人工数据集 1200 训练）
    fc._load_lda()        # LDA v2 K11 + dictionary（降权辅助）
    print("[Topic] warmup OK: semantic(LR)/LDA/rule loaded")


if __name__ == "__main__":
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from model_metrics import register_metrics
    register_metrics(app, lambda: MODEL_VERSION)
    warmup()
    print("[Topic] topic_fusion_v3_human_lr service ready on 5052")
    app.run(host=os.getenv("ML_SERVICE_HOST", "127.0.0.1"), port=5052, debug=False)

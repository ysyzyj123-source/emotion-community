"""回复友善度推理服务（ReplyBert）：输出攻击值 + 阳光值。

独立部署，监听 5053 端口。
接口: POST /predict  body: {"text": "..."}
返回: {
  "aggression": 0~1,   # 攻击值（越高越攻击）
  "sunshine": 0~1,     # 阳光值（越高越友善）
  "label": 攻击/友善/中性,
}

用法（在 ml 目录）：
    .venv\\Scripts\\python.exe reply\\server.py
"""
import os
import sys

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
sys.path.append(os.path.dirname(__file__))

from flask import Flask, request, jsonify
import torch
from transformers import AutoTokenizer, BertConfig

from model import ReplyBert

app = Flask(__name__)
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

BASE = os.path.join(os.path.dirname(__file__), "..")
V2 = os.getenv("REPLY_CANDIDATE") == "v2"
AUGMENT = V2 and os.getenv("REPLY_AUGMENT") == "1"
CANDIDATE = "reply_bert_v2_augmented" if AUGMENT else "reply_bert_v2_candidate"
MODEL_DIR = os.path.join(BASE, "data", "models", CANDIDATE if V2 else "reply_bert")


def load_model():
    global tokenizer, model
    tokenizer = AutoTokenizer.from_pretrained(MODEL_DIR)
    config = BertConfig.from_pretrained(MODEL_DIR)
    model = ReplyBert.from_pretrained(MODEL_DIR, config=config)
    model.to(device)
    model.eval()
    print(f"回复友善度模型已加载, 设备: {device}")


def label_of(aggression, sunshine):
    """根据攻击值/阳光值给出标签。"""
    if aggression >= 0.65:
        return "攻击"
    if sunshine >= 0.7:
        return "友善"
    return "中性"


@app.post("/predict")
def predict():
    data = request.get_json() or {}
    text = (data.get("text") or "").strip()
    if not text:
        return jsonify({"error": "text is empty"}), 400

    pair = ((data.get("context") or "")[:512], text) if V2 else (text,)
    inputs = tokenizer(*pair, truncation=True, padding=True, max_length=128, return_tensors="pt")
    inputs = {k: v.to(device) for k, v in inputs.items()}
    with torch.no_grad():
        out = model(**inputs)

    aggression = float(out["aggression"][0].item())
    sunshine = float(out["sunshine"][0].item())
    label = label_of(aggression, sunshine)

    return jsonify({
        "aggression": round(aggression, 4),
        "sunshine": round(sunshine, 4),
        "label": label,
        "model_version": CANDIDATE if V2 else "v1",
    })


if __name__ == "__main__":
    load_model()
    app.run(host=os.getenv("ML_SERVICE_HOST", "127.0.0.1"), port=5053, debug=False)

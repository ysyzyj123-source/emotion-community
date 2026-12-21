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
from pathlib import Path
import numpy as np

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
head = None
CAMPUS = os.getenv("EMPATHIA_CAMPUS_RELEASE")
campus_head = campus_encoder = None
if CAMPUS:
    MODEL_DIR = str(Path(CAMPUS) / "reply_bert")


def version():
    if CAMPUS:
        return "reply_campus_frozen"
    return CANDIDATE if V2 else ('reply_linear_v3' if head is not None else 'v1')


def load_model():
    global tokenizer, model, head, campus_head, campus_encoder
    tokenizer = AutoTokenizer.from_pretrained(MODEL_DIR)
    config = BertConfig.from_pretrained(MODEL_DIR)
    model = ReplyBert.from_pretrained(MODEL_DIR, config=config)
    model.to(device)
    model.eval()
    head = None
    path = Path(BASE)/'data/models/reply_linear_v3.npz'
    if CAMPUS:
        import joblib
        from sentence_transformers import SentenceTransformer
        campus_head = joblib.load(Path(CAMPUS) / "reply.joblib")
        campus_encoder = SentenceTransformer(str(Path(CAMPUS) / "encoder"), local_files_only=True)
        path = Path(CAMPUS) / "reply_linear_v3.npz"
    if CAMPUS or not V2 and os.getenv('EMPATHIA_REPLY_LEGACY') != '1' and path.is_file():
        try:
            with np.load(path, allow_pickle=False) as params:
                w,b = params['coef'],params['bias']
                if w.shape != (3,config.hidden_size) or b.shape != (3,) or not (np.isfinite(w).all() and np.isfinite(b).all()):
                    raise ValueError('invalid classifier')
                head = (torch.tensor(w,dtype=torch.float32,device=device),torch.tensor(b,dtype=torch.float32,device=device))
        except Exception:
            app.logger.exception('Reply classifier unavailable, using v1')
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
    with torch.inference_mode():
        pooled = model.bert(**inputs)[1]
        aggression = model.aggression_head(pooled).sigmoid().item()
        sunshine = model.sunshine_head(pooled).sigmoid().item()
        label = label_of(aggression, sunshine)
        if head is not None:
            label = ('中性','友善','攻击')[torch.nn.functional.linear(pooled,*head).argmax().item()]

    if campus_head is not None:
        context = (data.get("context") or "")[:512]
        embeddings = campus_encoder.encode([text, context + "。" + text], normalize_embeddings=True)
        scores = campus_head["clf"].predict_proba(embeddings.reshape(1, -1))[0]
        prior = torch.nn.functional.linear(pooled, *head).softmax(-1)[0].cpu().numpy()
        label = ("中性", "友善", "攻击")[int(np.argmax(scores + campus_head["prior"] * prior))]

    return jsonify({
        "aggression": round(aggression, 4),
        "sunshine": round(sunshine, 4),
        "label": label,
        "model_version": version(),
    })


if __name__ == "__main__":
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from model_metrics import register_metrics
    register_metrics(app, version)
    load_model()
    app.run(host=os.getenv("ML_SERVICE_HOST", "127.0.0.1"), port=5053, debug=False)

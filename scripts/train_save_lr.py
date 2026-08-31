# -*- coding: utf-8 -*-
"""训练并保存 topic_semantic_v2_human_lr：frozen text2vec embedding + LogisticRegression。
保存模型到 ml/data/models/topic_semantic_multi/lr_v2/"""
import os, sys, io, json
import numpy as np
import joblib
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from sklearn.linear_model import LogisticRegression

BASE = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))  # D:\毕设\代码
HUMAN = os.path.join(BASE, "ml", "sentiment", "人工训练数据")
OUT = os.path.join(BASE, "ml", "data", "models", "topic_semantic_multi", "lr_v2")
os.makedirs(OUT, exist_ok=True)
MODEL = "shibing624/text2vec-base-chinese"
LABELS = ["学业","恋爱","求职","游戏","家庭","心理","求助","找搭子","失物招领","市场","闲聊","生活"]

def encode(texts):
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer(MODEL)
    return np.array(m.encode(texts, normalize_embeddings=True))

def load(p):
    return [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]

tr = load(os.path.join(HUMAN, "topic_human_train.jsonl"))
X = encode([r["text"] for r in tr])
y = np.array([LABELS.index(r["primary_category"]) for r in tr])
clf = LogisticRegression(max_iter=2000, C=1.0, solver="lbfgs", random_state=42).fit(X, y)
joblib.dump(clf, os.path.join(OUT, "clf.joblib"))
# 保存 labels + 元信息
meta = {"model_version": "topic_semantic_v2_human_lr", "encoder": MODEL, "labels": LABELS,
        "train_samples": len(tr), "method": "frozen_text2vec_lr", "classes": clf.classes_.tolist()}
with open(os.path.join(OUT, "meta.json"), "w", encoding="utf-8") as f:
    json.dump(meta, f, ensure_ascii=False, indent=2)
print(f"LR 已保存到 {OUT}, classes={len(clf.classes_)}")
print("meta:", meta["model_version"])

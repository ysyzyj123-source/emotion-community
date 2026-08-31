# -*- coding: utf-8 -*-
"""Human Semantic 实验：corrected topic_human_train(1200) → Multi-Prototype K5/K8 + LogisticRegression。
评估 corrected topic_human_dev(300)。统一指标 + 求助/闲聊/心理 + boundary/hard + Confident/Uncertain。
"""
import os, sys, io, json, random
import numpy as np
# 不在顶层设置 stdout（避免被 import 时重复包装导致 I/O closed）
from sklearn.cluster import KMeans
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

BASE = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
DATA = os.path.join(BASE, "data", "topic")
HUMAN = os.path.join(BASE, "sentiment", "人工训练数据")
MODEL = "shibing624/text2vec-base-chinese"
LABELS = ["学业","恋爱","求职","游戏","家庭","心理","求助","找搭子","失物招领","市场","闲聊","生活"]
KEY = {"求助": "求助", "闲聊": "闲聊", "心理": "心理"}

def encode(texts):
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer(MODEL)
    return np.array(m.encode(texts, normalize_embeddings=True))

def load(p):
    return [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]

def classify_mp(emb, centroids):
    best, bs = None, -1
    for cat, c in centroids.items():
        s = float(np.max(c @ emb))
        if s > bs: bs, best = s, cat
    return best

def run_clf(name, train_rows, dev_rows):
    Xtr = encode([r["text"] for r in train_rows]); ytr = np.array([LABELS.index(r["primary_category"]) for r in train_rows])
    Xdev = encode([r["text"] for r in dev_rows]); ydev = [r["primary_category"] for r in dev_rows]
    if name.startswith("mp"):
        k = int(name[-1])
        centroids = {}
        tby = {}
        for r in train_rows: tby.setdefault(r["primary_category"], []).append(r["text"])
        for cat in LABELS:
            e = encode(tby.get(cat, []))
            km = KMeans(n_clusters=k, random_state=42, n_init=10).fit(e)
            cents = km.cluster_centers_
            norms = np.linalg.norm(cents, axis=1, keepdims=True)
            centroids[cat] = cents / np.maximum(norms, 1e-8)
        pred = [classify_mp(Xdev[i], centroids) for i in range(len(Xdev))]
    else:
        clf = LogisticRegression(max_iter=2000, C=1.0, solver="lbfgs", random_state=42).fit(Xtr, ytr)
        probs = clf.predict_proba(Xdev)
        conf_all = probs.max(axis=1)
        pred = [LABELS[i] for i in clf.predict(Xdev)]

    acc = accuracy_score(ydev, pred)
    mf1 = f1_score(ydev, pred, average="macro")
    print(f"\n===== {name} =====")
    print(f"Accuracy={acc:.4f} Macro-F1={mf1:.4f}")
    for l in LABELS:
        n = sum(1 for x in ydev if x == l)
        if n == 0: continue
        p = precision_score(ydev, pred, labels=[l], average=None)[0]
        r = recall_score(ydev, pred, labels=[l], average=None)[0]
        f = f1_score(ydev, pred, labels=[l], average=None)[0]
        star = " ★" if l in KEY else ""
        print(f"  {l}: P={p:.3f} R={r:.3f} F1={f:.3f} (n={n}){star}")
    # boundary / hard
    for diff, attr in [("boundary","boundary"), ("hard","difficulty")]:
        idx = [i for i,r in enumerate(dev_rows) if (r.get(attr)==1 if attr=="boundary" else r.get(attr)=="hard")]
        if idx:
            ok = sum(1 for i in idx if ydev[i]==pred[i])
            print(f"  {diff}: {ok}/{len(idx)} = {ok/len(idx)*100:.1f}%")
    # Confident / Uncertain（用 confidence 字段）
    conf_gt = [r.get("confidence","high") for r in dev_rows]
    print(f"  confidence=high: {sum(1 for c in conf_gt if c=='high')} | mid: {sum(1 for c in conf_gt if c=='mid')} | low: {sum(1 for c in conf_gt if c=='low')}")
    return {"name": name, "acc": acc, "mf1": mf1}

def main():
    tr = load(os.path.join(HUMAN, "topic_human_train.jsonl"))
    dv = load(os.path.join(HUMAN, "topic_human_dev.jsonl"))
    print(f"train={len(tr)} dev={len(dv)}")
    res = []
    res.append(run_clf("mp5", tr, dv))
    res.append(run_clf("mp8", tr, dv))
    res.append(run_clf("linear", tr, dv))
    print("\n=== 汇总 ===")
    for r in res:
        print(f"{r['name']}: Acc={r['acc']:.4f} MacroF1={r['mf1']:.4f}")

if __name__ == "__main__":
    main()

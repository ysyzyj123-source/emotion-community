# -*- coding: utf-8 -*-
"""现有 5051 完整推理链路（V3 + clean/关键词/阈值/valence 校准，不含 LLM 复核）在 test800 上的指标。
口径区别于裸模型 argmax；仅作“现有线上链路”参考。"""
import os, sys, json
import numpy as np
from sklearn.metrics import accuracy_score, f1_score, recall_score, precision_score
from scipy.stats import spearmanr

HERE = os.path.dirname(os.path.abspath(__file__))
SENT = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, SENT)
os.chdir(SENT)

RES = os.path.join(HERE, "results")
test = [json.loads(l) for l in open(os.path.normpath(os.path.join(HERE, "..", "..", "data", "类校园语料13400", "独立测试集800.jsonl")), encoding="utf-8") if l.strip()]

import server
server.load_model()
print("chain:", server.MODEL_VERSION, "attn_th", server.ATTENTION_THRESHOLD, "urg_th", server.URGENT_THRESHOLD)

SMAP = {"负向": 0, "正向": 1, "中性": 2}
EMAP = {"正常": 0, "关注": 1, "紧急": 2}
SREF = {"negative": 0, "positive": 1, "neutral": 2}
EREF = {"normal": 0, "attention": 1, "urgent": 2}
sp, ep, V = [], [], []
for r in test:
    o = server.infer(r["text"], allow_llm=False)
    sp.append(SMAP[o["sentiment"]]); ep.append(EMAP[o["emergency"]]); V.append(float(o["valence"]))
sp = np.array(sp); ep = np.array(ep); V = np.array(V)
s_true = np.array([SREF[r["sentiment"]] for r in test])
e_true = np.array([EREF[r["emergency"]] for r in test])
v_true = np.array([float(r["valence"]) for r in test])
res = {
    "n": len(test),
    "sentiment_acc": float(accuracy_score(s_true, sp)),
    "sentiment_macro_f1": float(f1_score(s_true, sp, average="macro")),
    "negative_recall": float(recall_score(s_true, sp, labels=[0], average=None)[0]),
    "negative_f1": float(f1_score(s_true, sp, labels=[0], average=None)[0]),
    "emergency_macro_f1": float(f1_score(e_true, ep, average="macro")),
    "urgent_recall": float(recall_score(e_true, ep, labels=[2], average=None)[0]),
    "urgent_precision": float(precision_score(e_true, ep, labels=[2], average=None)[0]),
    "urgent_f1": float(f1_score(e_true, ep, labels=[2], average=None)[0]),
    "attention_f1": float(f1_score(e_true, ep, labels=[1], average=None)[0]),
    "valence_mae": float(np.abs(V - v_true).mean()),
    "valence_rmse": float(np.sqrt(((V - v_true) ** 2).mean())),
    "valence_pearson": float(np.corrcoef(V, v_true)[0, 1]),
    "valence_spearman": float(spearmanr(V, v_true).statistic),
    "model_version": server.MODEL_VERSION,
    "attention_threshold": server.ATTENTION_THRESHOLD,
    "urgent_threshold": server.URGENT_THRESHOLD,
    "llm_recheck": "disabled (allow_llm=False)",
}
print(json.dumps(res, ensure_ascii=False, indent=1))
json.dump(res, open(os.path.join(RES, "eval_chain5051.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
np.savez(os.path.join(RES, "preds_5051_chain.npz"), sp=sp, ep=ep, V=V, s_true=s_true, e_true=e_true, v_true=v_true)
print("saved")

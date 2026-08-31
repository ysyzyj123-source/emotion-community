# -*- coding: utf-8 -*-
"""用 topic_fusion_v2_deepseek 评估 topic_human_dev 300条(人工标注)。"""
import os, sys, io, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "topic"))
from fusion_classifier import fusion_with_llm
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, classification_report, confusion_matrix

BASE = os.path.join(os.path.dirname(__file__), "..")
DEV = r'D:\毕设\代码\ml\sentiment\人工训练数据\topic_human_dev.jsonl'
LABELS = ["学业","恋爱","求职","游戏","家庭","心理","求助","找搭子","失物招领","市场","闲聊","生活"]

rows = [json.loads(l) for l in open(DEV, encoding='utf-8') if l.strip()]
print(f"评估 {len(rows)} 条 topic_human_dev")

y_true, y_pred, metas = [], [], []
for r in rows:
    res, triggered = fusion_with_llm(r["text"])
    y_true.append(r["primary_category"])
    y_pred.append(res["final_category"])
    metas.append({"text": r["text"], "true": r["primary_category"], "pred": res["final_category"],
                  "boundary": r.get("boundary", 0), "diff": r.get("difficulty", "normal")})

acc = accuracy_score(y_true, y_pred)
mf1 = f1_score(y_true, y_pred, average="macro")
print(f"\n===== topic_fusion_v2_deepseek on topic_human_dev =====")
print(f"Accuracy={acc:.4f} Macro-F1={mf1:.4f}")
print("\n=== 每类 P/R/F1 ===")
for i, l in enumerate(LABELS):
    p = precision_score(y_true, y_pred, labels=[l], average=None)[0] if l in y_pred else 0
    r = recall_score(y_true, y_pred, labels=[l], average=None)[0]
    f = f1_score(y_true, y_pred, labels=[l], average=None)[0]
    n = sum(1 for x in y_true if x == l)
    print(f"  {l}: P={p:.3f} R={r:.3f} F1={f:.3f} (n={n})")

# boundary 样本
b = [m for m in metas if m["boundary"] == 1]
nb = [m for m in metas if m["boundary"] == 0]
if b: print(f"\nboundary=1: {sum(1 for m in b if m['true']==m['pred'])}/{len(b)} = {sum(1 for m in b if m['true']==m['pred'])/len(b)*100:.1f}%")
if nb: print(f"boundary=0: {sum(1 for m in nb if m['true']==m['pred'])}/{len(nb)} = {sum(1 for m in nb if m['true']==m['pred'])/len(nb)*100:.1f}%")

# 关键混淆
print("\n=== 20条误分类 ===")
mis = [m for m in metas if m["true"] != m["pred"]]
for m in mis[:20]:
    print(f"  真={m['true']} 判={m['pred']} b={m['boundary']} | {m['text'][:22]}")
print(f"\n误分类总数: {len(mis)}")

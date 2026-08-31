# -*- coding: utf-8 -*-
"""Fusion v3 (topic_fusion_v3_human_lr) 完整评估 on corrected Dev 300。
统计：Acc/MacroF1/uncertain/DeepSeek调用/救回改错/各类F1。"""
import os, sys, io, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "topic"))
from fusion_classifier import fusion, _llm_calls
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

BASE = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
HUMAN = os.path.join(BASE, "sentiment", "人工训练数据")
LABELS = ["学业","恋爱","求职","游戏","家庭","心理","求助","找搭子","失物招领","市场","闲聊","生活"]

dev = [json.loads(l) for l in open(os.path.join(HUMAN, "topic_human_dev.jsonl"), encoding='utf-8') if l.strip()]
_llm_calls["count"] = 0; _llm_calls["fail"] = 0

y_true, y_pred, unc_count, metas = [], [], 0, []
for r in dev:
    res = fusion(r["text"])
    y_true.append(r["primary_category"]); y_pred.append(res["final_category"])
    if res["uncertain"]: unc_count += 1
    metas.append({"true": r["primary_category"], "pred": res["final_category"],
                  "src": res["decision_source"], "unc": res["uncertain"]})

acc = accuracy_score(y_true, y_pred)
mf1 = f1_score(y_true, y_pred, average="macro")
print(f"Accuracy={acc:.4f} Macro-F1={mf1:.4f}")
print(f"uncertain_rate={unc_count/len(dev):.3f} ({unc_count}/{len(dev)})")
print(f"DeepSeek 调用={_llm_calls['count']} (rate={_llm_calls['count']/len(dev)*100:.1f}%) 失败={_llm_calls['fail']}")
# DeepSeek 救回/改错
ds_metas = [m for m in metas if m["src"] == "deepseek_recheck"]
saved = [m for m in ds_metas if m["true"] == m["pred"]]
ds_low = [m for m in metas if m["src"] == "fusion_low_llm_confidence"]
print(f"DeepSeek 采用: {len(ds_metas)} 条, 其中正确(救回)={sum(1 for m in ds_metas if m['true']==m['pred'])}")
# 各类 F1
print("\n各类:")
for l in LABELS:
    n = sum(1 for x in y_true if x == l)
    p = precision_score(y_true, y_pred, labels=[l], average=None)[0]
    r = recall_score(y_true, y_pred, labels=[l], average=None)[0]
    f = f1_score(y_true, y_pred, labels=[l], average=None)[0]
    print(f"  {l}: P={p:.3f} R={r:.3f} F1={f:.3f} (n={n})")
# 决策来源分布
from collections import Counter
print("\n决策来源:", dict(Counter(m["src"] for m in metas)))

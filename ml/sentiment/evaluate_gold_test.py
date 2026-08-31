# -*- coding: utf-8 -*-
"""Gold Test 最终验收（冻结模型：topic_semantic_v2_human_lr + topic_fusion_v3_human_lr）。

纪律（Gold Test 是最终验收，不是新的 Dev）：
- 不根据 Gold Test 结果再改模型、阈值、门控、训练集、规则。
- 只记录结果并分析。即便只有 87%/88%，也先接受并分析，不得刷分。

统计：Acc/MacroF1/uncertain/DeepSeek调用/救回改错/各类F1/决策来源分布。
"""
import os, sys, io, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "topic"))
from fusion_classifier import fusion, _llm_calls
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

BASE = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
HUMAN = os.path.join(BASE, "sentiment", "人工训练数据")
LABELS = ["学业","恋爱","求职","游戏","家庭","心理","求助","找搭子","失物招领","市场","闲聊","生活"]

gold = [json.loads(l) for l in open(os.path.join(HUMAN, "topic_gold_test.jsonl"), encoding='utf-8') if l.strip()]
_llm_calls["count"] = 0; _llm_calls["fail"] = 0

y_true, y_pred, unc_count, metas = [], [], 0, []
for r in gold:
    res = fusion(r["text"])
    y_true.append(r["primary_category"]); y_pred.append(res["final_category"])
    if res["uncertain"]: unc_count += 1
    metas.append({"true": r["primary_category"], "pred": res["final_category"],
                  "src": res["decision_source"], "unc": res["uncertain"]})

acc = accuracy_score(y_true, y_pred)
mf1 = f1_score(y_true, y_pred, average="macro")
print(f"==== GOLD TEST（冻结模型） {len(gold)} 条 ====")
print(f"Accuracy={acc:.4f} Macro-F1={mf1:.4f}")
print(f"uncertain_rate={unc_count/len(gold):.3f} ({unc_count}/{len(gold)})")
print(f"DeepSeek 调用={_llm_calls['count']} (rate={_llm_calls['count']/len(gold)*100:.1f}%) 失败={_llm_calls['fail']}")
ds_metas = [m for m in metas if m["src"] == "deepseek_recheck"]
print(f"DeepSeek 采用: {len(ds_metas)} 条, 其中正确(救回)={sum(1 for m in ds_metas if m['true']==m['pred'])}")
print("\n各类:")
for l in LABELS:
    n = sum(1 for x in y_true if x == l)
    p = precision_score(y_true, y_pred, labels=[l], average=None)[0]
    r = recall_score(y_true, y_pred, labels=[l], average=None)[0]
    f = f1_score(y_true, y_pred, labels=[l], average=None)[0]
    print(f"  {l}: P={p:.3f} R={r:.3f} F1={f:.3f} (n={n})")
from collections import Counter
print("\n决策来源:", dict(Counter(m["src"] for m in metas)))
# 错误明细（用于分析，不作为调参依据）
print("\n错误明细（仅记录分析）:")
for m in metas:
    if m["true"] != m["pred"]:
        print(f"  true={m['true']} pred={m['pred']} src={m['src']} unc={m['unc']}")

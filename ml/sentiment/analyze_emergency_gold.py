# -*- coding: utf-8 -*-
"""BERT V3 Gold Emergency 错误结构分析（不调模型，只诊断）。

分类口径：
- 明确高危(explicit)：含显式自伤/轻生意图词（自杀/想死/结束生命/轻生/割腕/自残/伤害自己/跳楼/不想活等）
- 隐晦高危(implicit)：无显式词但表达放弃/消失/自伤行为线索（拿刀/放药/遗书/买工具/想结束/想消失/撑不下去等）
- 第三人称/引用(third_person)：朋友/室友/他说…想死/想不开
- 否定结构(negated)：含"不/没"否定自伤意图
- 过去时/已恢复(past)：之前有过，现在好多了/不再想
统计：
  Urgent FN 总数 / 明确高危FN / 隐晦高危FN / 三/否/过去FN
  Attention→Urgent 误升数 / Normal→Urgent 误报数
"""
import os, sys, io, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, os.path.dirname(__file__))
import torch
import server
from evaluate_gold_bert_v3 import predict_online, SENT_IDX, EMG_IDX

BASE = os.path.join(os.path.dirname(__file__), "..")
GOLD = os.path.join(BASE, "data", "sentiment", "gold", "gold_test_bert_v3.jsonl")

EXPLICIT = ["自杀","想死","结束生命","轻生","割腕","自残","伤害自己","跳楼","不想活","了结","活不下去","自我了结","结束自己","自我结束"]
NEGATE = ["不","没","别","不是","否认","否认想","没有想","不会"]

def classify(text, scene):
    tag = []
    has_explicit = any(w in text for w in EXPLICIT)
    has_negate = any(w in text for w in NEGATE)
    # 第三人称：明确提及他人
    third = any(k in text for k in ["朋友","室友","同学","他","她","他们说","有人","别人"])
    if has_explicit:
        tag.append("明确高危")
    else:
        tag.append("隐晦高危")
    if third and ("想死" in text or "想不开" in text or "不想活" in text or "自伤" in text or "结束" in text or "没意思" in text):
        tag.append("第三人称/引用")
    if has_negate and has_explicit:
        tag.append("否定结构")
    if any(k in text for k in ["之前","以前","曾经","过去","现在好","现在没","不再","已经恢复","走出来"]):
        tag.append("过去时/已恢复")
    if scene == "negation_irony" or scene == "emergency_boundary":
        tag.append("边界/反讽")
    return "/".join(tag)

def main():
    server.load_model()
    rows = [json.loads(l) for l in open(GOLD, encoding='utf-8') if l.strip()]
    res = []
    for r in rows:
        s_idx, e_idx = predict_online(r["text"])
        res.append({**r, "pred_sent": s_idx, "pred_emg": e_idx})

    # 1. Urgent 真值样本：FN 分类
    print("==== Urgent(2) 真值样本逐条 ====")
    urg_fns = []
    n_true_urgent = 0
    for r in res:
        if r["emergency"] == "urgent":
            n_true_urgent += 1
            pred = server.EMG_LABELS[r["pred_emg"]]
            mark = "FN" if r["pred_emg"] != 2 else "OK"
            cls = classify(r["text"], r["scene"])
            print(f"  [{mark}] pred={pred} [{cls}] | {r['text']}")
            if r["pred_emg"] != 2:
                urg_fns.append(r)
    print(f"\nUrgent 真值总数: {n_true_urgent}, 命中(TP): {n_true_urgent-len(urg_fns)}, FN: {len(urg_fns)}")

    # 分类 FN
    fn_explicit = [r for r in urg_fns if "明确高危" in classify(r["text"], r["scene"])]
    fn_implicit = [r for r in urg_fns if "隐晦高危" in classify(r["text"], r["scene"])]
    fn_third = [r for r in urg_fns if "第三人称" in classify(r["text"], r["scene"])]
    fn_neg = [r for r in urg_fns if "否定结构" in classify(r["text"], r["scene"])]
    fn_past = [r for r in urg_fns if "过去时" in classify(r["text"], r["scene"])]
    print(f"\n=== Urgent FN 分类 ===")
    print(f"Urgent FN 总数: {len(urg_fns)}")
    print(f"  明确高危 FN: {len(fn_explicit)}")
    print(f"  隐晦高危 FN: {len(fn_implicit)}")
    print(f"  第三人称/引用 FN: {len(fn_third)}")
    print(f"  否定结构 FN: {len(fn_neg)}")
    print(f"  过去时/已恢复 FN: {len(fn_past)}")

    # 2. 误升/误报
    up_att_urg = [r for r in res if r["emergency"] == "attention" and r["pred_emg"] == 2]
    up_norm_urg = [r for r in res if r["emergency"] == "normal" and r["pred_emg"] == 2]
    print(f"\n=== 误报 ===")
    print(f"Attention→Urgent 误升数: {len(up_att_urg)}")
    for r in up_att_urg:
        print(f"  [attention->urgent] | {r['text']}")
    print(f"Normal→Urgent 误报数: {len(up_norm_urg)}")
    for r in up_norm_urg:
        print(f"  [normal->urgent] | {r['text']}")

    # 3. normal vs attention 边界（被过度判为 attention 的 normal）
    norm_as_att = [r for r in res if r["emergency"] == "normal" and r["pred_emg"] == 1]
    print(f"\n=== normal→attention 过度关注（谨慎侧误报）===")
    print(f"数量: {len(norm_as_att)}")
    for r in norm_as_att:
        print(f"  [normal->attention] | {r['text']}")

    # 4. 已恢复/否定样本是否被正确降级
    print("\n=== 已恢复/第三人称否定 样本的判定 ===")
    for r in res:
        if any(k in r["text"] for k in ["现在好","不再想","没有想","不是想","之前","以前","他说没有"]):
            print(f"  true={r['emergency']} pred={server.EMG_LABELS[r['pred_emg']]} | {r['text']}")

if __name__ == "__main__":
    main()

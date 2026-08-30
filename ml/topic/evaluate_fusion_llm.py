"""Fusion v2 + DeepSeek 评估（冻结 semantic_val）。
重点：B 类(semantic_gap<0.03)调用前/后准确率、整体 Macro-F1、API失败数、调用比例。
"""
import os, sys, io, json
import numpy as np
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, os.path.dirname(__file__))
import fusion_classifier
from fusion_classifier import fusion_with_llm, _llm_calls
from sklearn.metrics import accuracy_score, f1_score

BASE = os.path.join(os.path.dirname(__file__), "..")
VAL = os.path.join(BASE, "data", "models", "semantic", "semantic_val.jsonl")
GAP = 0.03


def main():
    rows = [json.loads(l) for l in open(VAL, encoding='utf-8') if l.strip()]
    print(f"评估 {len(rows)} 条 (semantic_val 冻结) + DeepSeek")

    y_true, y_pred = [], []
    b_true, b_pred_before, b_pred_after = [], [], []
    llm_used = 0
    for r in rows:
        res, triggered = fusion_with_llm(r["text"])
        y_true.append(r["label"]); y_pred.append(res["final_category"])
        if triggered:
            llm_used += 1
        # 记录调用前 fusion 类别（decision_source 覆盖前）用于 B 类对比
        # fusion() 会在 fusion_with_llm 内被调用；这里需要调用前 pred
        base_res = fusion_classifier.fusion(r["text"])
        gap = res.get("top1_top2_gap", 0.0)
        if gap < GAP:
            b_true.append(r["label"])
            b_pred_before.append(base_res["final_category"])
            b_pred_after.append(res["final_category"])

    acc = accuracy_score(y_true, y_pred)
    mf1 = f1_score(y_true, y_pred, average="macro")
    print(f"\n===== Fusion v2 + DeepSeek =====")
    print(f"Accuracy={acc:.4f} Macro-F1={mf1:.4f}")
    print(f"baseline: Fusion v2 (no llm) MacroF1=0.7748")
    print(f"DeepSeek 调用数={llm_used} 失败数={_llm_calls['fail']}")

    if b_true:
        acc_before = sum(1 for a, b in zip(b_true, b_pred_before) if a == b) / len(b_true)
        acc_after = sum(1 for a, b in zip(b_true, b_pred_after) if a == b) / len(b_true)
        print(f"\nB类(gap<{GAP}): n={len(b_true)}")
        print(f"  DeepSeek前准确率={acc_before:.4f}")
        print(f"  DeepSeek后准确率={acc_after:.4f}")
    print(f"\n理论: 若其余不变, 整体提升≈{len(b_true)/len(rows)*(acc_after-acc_before)*100:.2f}%")


if __name__ == "__main__":
    main()

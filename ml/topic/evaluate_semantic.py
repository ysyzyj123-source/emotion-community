# -*- coding: utf-8 -*-
"""semantic_val 纯语义评估（prototype 余弦分类）。
输出: Accuracy/MacroF1/P-R-F1 每类/混淆矩阵/short&hard准确率/平均score/gap/低置信准确率/典型误分类。
"""
import os, sys, io, json
import numpy as np
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, os.path.dirname(__file__))
from semantic_classifier import classify

BASE = os.path.join(os.path.dirname(__file__), "..")
VAL = os.path.join(BASE, "data", "models", "semantic", "semantic_val.jsonl")

LABELS = ["学业","恋爱","求职","游戏","家庭","心理","求助","找搭子","失物招领","市场","闲聊","生活"]


def main():
    rows = [json.loads(l) for l in open(VAL, encoding='utf-8') if l.strip()]
    print(f"评估 {len(rows)} 条")

    y_true, y_pred, metas = [], [], []
    top1_scores, gaps = [], []
    for r in rows:
        res = classify(r["text"])
        pred = res["semantic_primary"]
        y_true.append(r["label"]); y_pred.append(pred)
        metas.append({"text": r["text"], "true": r["label"], "pred": pred,
                      "score": res["semantic_score"], "top2": res["semantic_top2"],
                      "gap": res["semantic_gap"], "difficulty": r.get("difficulty", "normal")})
        top1_scores.append(res["semantic_score"]); gaps.append(res["semantic_gap"])

    from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, confusion_matrix, classification_report
    acc = accuracy_score(y_true, y_pred)
    mf1 = f1_score(y_true, y_pred, average="macro")
    print(f"\nOverall Accuracy: {acc:.4f}")
    print(f"Macro-F1: {mf1:.4f}")
    print("\n=== 每类 Precision/Recall/F1 ===")
    print(classification_report(y_true, y_pred, labels=LABELS, digits=3))
    print("\n=== Confusion Matrix ===")
    cm = confusion_matrix(y_true, y_pred, labels=LABELS)
    print("      " + " ".join(f"{l[:2]:>3}" for l in LABELS))
    for i, l in enumerate(LABELS):
        print(f"{l[:4]:<5} " + " ".join(f"{cm[i][j]:>3}" for j in range(len(LABELS))))

    # short / hard 准确率
    import collections
    for diff in ["normal","short","hard","confuse"]:
        sub = [m for m in metas if m["difficulty"] == diff]
        if sub:
            a = sum(1 for m in sub if m["true"] == m["pred"]) / len(sub)
            print(f"{diff} 准确率: {a:.4f}  (n={len(sub)})")

    # 平均 top1 score / gap
    print(f"\n平均 Top1 score: {np.mean(top1_scores):.4f}")
    print(f"平均 Top1-Top2 gap: {np.mean(gaps):.4f}")

    # 低置信准确率
    def acc_of(cond):
        sub = [m for m in metas if cond(m)]
        if not sub: return None, 0
        return (sum(1 for m in sub if m["true"] == m["pred"]) / len(sub), len(sub))
    for desc, cond in [("score<0.40", lambda m: m["score"] < 0.40),
                       ("gap<0.05", lambda m: m["gap"] < 0.05),
                       ("score<0.40 & gap<0.05", lambda m: m["score"] < 0.40 and m["gap"] < 0.05)]:
        a, n = acc_of(cond)
        if n: print(f"{desc}: 准确率={a:.4f} (n={n})")

    # 典型误分类（前20-30条）
    mis = [m for m in metas if m["true"] != m["pred"]]
    mis.sort(key=lambda m: m["gap"])  # gap 小 = 更不确定
    print(f"\n=== 典型误分类 ({len(mis)} 条, 按gap升序取25) ===")
    for m in mis[:25]:
        print(f"  {m['text']} | 真={m['true']} 判={m['pred']} score={m['score']} top2={m['top2']} gap={m['gap']} [{m['difficulty']}]")


if __name__ == "__main__":
    main()

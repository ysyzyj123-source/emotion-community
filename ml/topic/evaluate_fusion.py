"""Fusion v1 在冻结 semantic_val 上的系统评估。
输出: Accuracy/MacroF1/每类P-R-F1/分层准确率/uncertain统计/冲突样本。
"""
import os, sys, io, json
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import fusion_classifier  # 其内部已设置 utf-8 stdout
from fusion_classifier import fusion
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, classification_report

BASE = os.path.join(os.path.dirname(__file__), "..")
VAL = os.path.join(BASE, "data", "models", "semantic", "semantic_val.jsonl")
LABELS = ["学业","恋爱","求职","游戏","家庭","心理","求助","找搭子","失物招领","市场","闲聊","生活"]


def main():
    rows = [json.loads(l) for l in open(VAL, encoding='utf-8') if l.strip()]
    print(f"评估 {len(rows)} 条 (semantic_val 冻结)")

    y_true, y_pred, metas = [], [], []
    for r in rows:
        res = fusion(r["text"])
        y_true.append(r["label"]); y_pred.append(res["final_category"])
        metas.append({"text": r["text"], "true": r["label"], "pred": res["final_category"],
                      "score": res["final_score"], "gap": res["top1_top2_gap"],
                      "uncertain": res["uncertain"], "diff": r.get("difficulty", "normal"),
                      "sem_cat": res["semantic_category"], "lda_cat": res["lda_category"],
                      "rule_cat": res["rule_category"]})

    acc = accuracy_score(y_true, y_pred)
    mf1 = f1_score(y_true, y_pred, average="macro")
    print(f"\n===== Fusion v1 on semantic_val =====")
    print(f"Accuracy={acc:.4f} Macro-F1={mf1:.4f}")
    print(f"\nbaseline对比: Prototype v1=0.7068 | Multi-K8=0.7639 | Fusion={mf1:.4f}")

    pr = precision_score(y_true, y_pred, labels=LABELS, average=None)
    rc = recall_score(y_true, y_pred, labels=LABELS, average=None)
    f1s = f1_score(y_true, y_pred, labels=LABELS, average=None)
    print("\n=== 每类 P/R/F1 ===")
    for i, l in enumerate(LABELS):
        print(f"  {l}: P={pr[i]:.3f} R={rc[i]:.3f} F1={f1s[i]:.3f}")

    print("\n=== 分层准确率 ===")
    for diff in ["normal","short","hard","confuse"]:
        sub = [m for m in metas if m["diff"] == diff]
        if sub:
            a = sum(1 for m in sub if m["true"]==m["pred"])/len(sub)
            print(f"  {diff}: {a:.4f} (n={len(sub)})")

    # uncertain 统计
    unc = [m for m in metas if m["uncertain"]]
    not_unc = [m for m in metas if not m["uncertain"]]
    unc_rate = len(unc)/len(metas)
    unc_acc = sum(1 for m in unc if m["true"]==m["pred"])/len(unc) if unc else 0
    notunc_acc = sum(1 for m in not_unc if m["true"]==m["pred"])/len(not_unc) if not_unc else 0
    print(f"\nuncertain_rate={unc_rate:.4f} ({len(unc)}/{len(metas)})")
    print(f"uncertain 样本准确率={unc_acc:.4f}")
    print(f"uncertain=false 样本准确率={notunc_acc:.4f}")
    print(f"平均 Top1 score={np.mean([m['score'] for m in metas]):.4f} 平均 gap={np.mean([m['gap'] for m in metas]):.4f}")

    # 冲突样本分析
    print("\n=== 冲突样本（LDA/Semantic 不一致，看 Fusion 结果）===")
    conflicts = [m for m in metas if m["sem_cat"] != m["lda_cat"]]
    print(f"共 {len(conflicts)} 条 semantic≠lda")
    print("  LDA错Semantic对被纠正:")
    corr = [m for m in conflicts if m["true"] == m["sem_cat"] and m["pred"] == m["true"]]
    print(f"  {len(corr)} 条 (semantic对, fusion跟随semantic正确)")

    # 典型误分类/uncertain 20条
    print("\n=== 20条典型(误分类+uncertain) ===")
    ranked = sorted([m for m in metas if m["true"]!=m["pred"] or m["uncertain"]],
                    key=lambda m: m["gap"])
    for m in ranked[:20]:
        mark = "UNCERTAIN" if m["uncertain"] else ""
        print(f"  [{mark}] {m['text'][:22]} | 真={m['true']} 判={m['pred']} sem={m['sem_cat']} lda={m['lda_cat']} rule={m['rule_cat']} score={m['score']:.2f} gap={m['gap']:.3f} [{m['diff']}]")


if __name__ == "__main__":
    main()

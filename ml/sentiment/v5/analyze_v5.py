# -*- coding: utf-8 -*-
"""V5 结果分析：混淆矩阵、bootstrap CI、配对差异、按板块。"""
import os, json
import numpy as np
from sklearn.metrics import confusion_matrix, classification_report, f1_score, accuracy_score, recall_score

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
TEST = os.path.normpath(os.path.join(HERE, "..", "..", "data", "类校园语料13400", "独立测试集800.jsonl"))
MODELS = [("V3_baseline", "V3-baseline"), ("V5_A", "V5-A"), ("V5_B", "V5-B"), ("V5_C", "V5-C")]
SNAME = ["negative", "positive", "neutral"]
ENAME = ["normal", "attention", "urgent"]


def load(tag):
    d = np.load(os.path.join(RES, f"preds_{tag}.npz"), allow_pickle=True)
    return {k: d[k] for k in d.files}


def macro_f1(y, p):
    return f1_score(y, p, average="macro")


def boot_tag(pred):
    s = pred["s_true"]; e = pred["e_true"]; v = pred["v_true"]; sp = pred["sp"]; ep = pred["ep"]; V = pred["V"]
    n = len(s); B = 2000
    rng = np.random.default_rng(2026)
    idx = rng.integers(0, n, size=(B, n))
    out = {k: np.empty(B) for k in ["sentiment_acc", "sentiment_macro_f1", "emergency_macro_f1", "urgent_recall", "valence_mae"]}
    for b in range(B):
        ii = idx[b]
        out["sentiment_acc"][b] = (sp[ii] == s[ii]).mean()
        out["sentiment_macro_f1"][b] = f1_score(s[ii], sp[ii], average="macro")
        out["emergency_macro_f1"][b] = f1_score(e[ii], ep[ii], average="macro")
        out["urgent_recall"][b] = ((ep[ii] == 2) & (e[ii] == 2)).sum() / (e[ii] == 2).sum()
        out["valence_mae"][b] = np.abs(V[ii] - v[ii]).mean()
    return out, idx


def main():
    preds = {tag: load(tag) for tag, _ in MODELS}
    report = {}
    # confusion matrices
    for tag, label in MODELS:
        p = preds[tag]
        print("\n==", tag)
        print("sentiment confusion (rows=true neg,pos,neu; cols=pred):")
        print(confusion_matrix(p["s_true"], p["sp"], labels=[0, 1, 2]))
        print("emergency confusion (rows=true normal,attention,urgent):")
        print(confusion_matrix(p["e_true"], p["ep"], labels=[0, 1, 2]))
        report[tag] = {
            "sent_confusion": confusion_matrix(p["s_true"], p["sp"], labels=[0, 1, 2]).tolist(),
            "emg_confusion": confusion_matrix(p["e_true"], p["ep"], labels=[0, 1, 2]).tolist(),
            "sent_report": classification_report(p["s_true"], p["sp"], labels=[0, 1, 2], target_names=SNAME, digits=4, output_dict=True),
            "emg_report": classification_report(p["e_true"], p["ep"], labels=[0, 1, 2], target_names=ENAME, digits=4, output_dict=True),
        }

    # bootstrap CIs
    boots = {}
    for tag, _ in MODELS:
        b, idx = boot_tag(preds[tag]); boots[tag] = b
        print("\n", tag, "bootstrap 95% CI:")
        for k in b:
            lo, hi = np.percentile(b[k], [2.5, 97.5])
            print(f"   {k:22s} {b[k].mean():.4f} [{lo:.4f}, {hi:.4f}]")
        report[tag]["bootstrap_ci"] = {k: {"mean": float(b[k].mean()), "lo": float(np.percentile(b[k], 2.5)), "hi": float(np.percentile(b[k], 97.5))} for k in b}

    # paired diffs using same resamples
    pairs = [("V5_C", "V5_A"), ("V5_C", "V5_B"), ("V5_A", "V5_B"), ("V5_A", "V3_baseline"), ("V5_C", "V3_baseline")]
    diffs = {}
    print("\n=== paired bootstrap diffs (positive = first better for acc/f1; for MAE negative = first better) ===")
    for a, b in pairs:
        dd = {}
        for k in boots[a]:
            d = boots[a][k] - boots[b][k]
            lo, hi = np.percentile(d, [2.5, 97.5])
            # two-sided bootstrap p approx
            p = min(1.0, 2 * min((d <= 0).mean(), (d >= 0).mean()))
            dd[k] = {"diff_mean": float(d.mean()), "lo": float(lo), "hi": float(hi), "p_approx": float(p)}
            print(f"  {a} - {b:12s} {k:22s} diff {d.mean():+.4f} [{lo:+.4f},{hi:+.4f}] p~{p:.4f}")
        diffs[f"{a}_vs_{b}"] = dd
    report["paired_diffs"] = diffs

    # per-category sentiment acc for C and baseline
    cats = {json.loads(l)["id"]: json.loads(l)["category"] for l in open(TEST, encoding="utf-8") if l.strip()}
    cat_ids = np.array([cats.get(i, "?") for i in preds["V5_C"]["ids"]])
    pc = {}
    for tag, _ in MODELS:
        p = preds[tag]
        accs = {}
        for c in sorted(set(cat_ids)):
            m = cat_ids == c
            accs[c] = {"n": int(m.sum()), "sent_acc": float((p["sp"][m] == p["s_true"][m]).mean()),
                       "emg_macro_f1": float(f1_score(p["e_true"][m], p["ep"][m], average="macro")) if m.sum() > 5 else None}
        pc[tag] = accs
    report["per_category"] = pc
    # print compact per-category C
    print("\n== per-category V5-C vs V3 baseline (sent_acc):")
    for c in sorted(pc["V5_C"]):
        print(f"  {c:6s} n={pc['V5_C'][c]['n']:3d}  base {pc['V3_baseline'][c]['sent_acc']:.3f} -> C {pc['V5_C'][c]['sent_acc']:.3f}")

    json.dump(report, open(os.path.join(RES, "analysis_v5.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\nsaved", os.path.join(RES, "analysis_v5.json"))


if __name__ == "__main__":
    main()

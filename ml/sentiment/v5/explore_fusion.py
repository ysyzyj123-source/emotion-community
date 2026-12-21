# -*- coding: utf-8 -*-
"""探索 V3（现线上）与 V5-C 融合：验证集调权重，测试集只做最终确认（探索性）。"""
import os, sys, json
import numpy as np
import torch
from sklearn.metrics import f1_score, accuracy_score, recall_score, precision_score
from scipy.stats import pearsonr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from eval_v5 import load_model, predict, calc
from train_v5 import CKPT, MultiTaskBert, MultiTaskBertV5, load_v3_model
from transformers import AutoTokenizer

BASE = os.path.normpath(os.path.join(HERE, "..", ".."))
VAL = os.path.join(HERE, "data", "new_val.jsonl")
TEST = os.path.join(BASE, "data", "类校园语料13400", "独立测试集800.jsonl")
MODELS = os.path.join(BASE, "data", "models", "v5_experiments")
SNAME = ["neg", "pos", "neu"]; ENAME = ["normal", "attention", "urgent"]


def softmax(x):
    x = x - x.max(axis=1, keepdims=True)
    e = np.exp(x)
    return e / e.sum(axis=1, keepdims=True)


def load_val():
    rows = [json.loads(l) for l in open(VAL, encoding="utf-8") if l.strip()]
    texts = [r["text"] for r in rows]
    return rows, texts, np.array([r["sentiment"] for r in rows]), np.array([r["emergency"] for r in rows]), np.array([r["valence"] for r in rows], dtype=float)


def metr(s_true, e_true, v_true, S, E, V):
    sp = S.argmax(-1); ep = E.argmax(-1)
    return {"sent_acc": accuracy_score(s_true, sp), "sent_macro_f1": f1_score(s_true, sp, average="macro"),
            "emg_macro_f1": f1_score(e_true, ep, average="macro"),
            "urgent_recall": recall_score(e_true, ep, labels=[2], average=None)[0],
            "urgent_precision": precision_score(e_true, ep, labels=[2], average=None)[0],
            "val_mae": np.abs(V - v_true).mean(), "val_pearson": pearsonr(V, v_true)[0]}


def get_preds(tag, texts):
    if tag == "V3":
        tok = AutoTokenizer.from_pretrained(CKPT)
        m = load_v3_model(MultiTaskBert)
        m.eval()
        return predict(tok, m, texts)
    else:
        p = os.path.join(MODELS, "V5-C")
        tok, m = load_model(p, is_v3=False)
        return predict(tok, m, texts)


def main():
    rows, texts, s_t, e_t, v_t = load_val()
    print("val", len(texts))
    S3, E3, V3 = get_preds("V3", texts)
    S5, E5, V5 = get_preds("V5C", texts)
    np.savez(os.path.join(HERE, "results", "preds_val_V3_V5C.npz"), S3=S3, E3=E3, V3=V3, S5=S5, E5=E5, V5=V5,
             s_true=s_t, e_true=e_t, v_true=v_t)
    # complementarity on val
    sp3 = S3.argmax(-1); sp5 = S5.argmax(-1); ep3 = E3.argmax(-1); ep5 = E5.argmax(-1)
    print("VAL sentiment: both correct", int(((sp3 == s_t) & (sp5 == s_t)).sum()), "only V3", int(((sp3 == s_t) & (sp5 != s_t)).sum()),
          "only V5C", int(((sp3 != s_t) & (sp5 == s_t)).sum()), "neither", int(((sp3 != s_t) & (sp5 != s_t)).sum()))
    print("VAL emergency: both correct", int(((ep3 == e_t) & (ep5 == e_t)).sum()), "only V3", int(((ep3 == e_t) & (ep5 != e_t)).sum()),
          "only V5C", int(((ep3 != e_t) & (ep5 == e_t)).sum()), "neither", int(((ep3 != e_t) & (ep5 != e_t)).sum()))

    P3s, P5s = softmax(S3), softmax(S5); P3e, P5e = softmax(E3), softmax(E5)
    def comb(alpha_s, alpha_e, alpha_v, mode="prob"):
        if mode == "prob":
            S = alpha_s * P3s + (1 - alpha_s) * P5s
            E = alpha_e * P3e + (1 - alpha_e) * P5e
            V = alpha_v * V3 + (1 - alpha_v) * V5
        else:  # geometric mean of probs
            S = np.exp(alpha_s * np.log(P3s + 1e-9) + (1 - alpha_s) * np.log(P5s + 1e-9))
            E = np.exp(alpha_e * np.log(P3e + 1e-9) + (1 - alpha_e) * np.log(P5e + 1e-9))
            V = alpha_v * V3 + (1 - alpha_v) * V5
        return metr(s_t, e_t, v_t, S, E, V)
    print("\nVAL grid (alpha=weight of V3; 0 = V5-C alone):")
    for a in [0, 0.1, 0.2, 0.3, 0.4, 0.5]:
        m = comb(a, a, a)
        print(f"  alpha={a:.1f} prob: sent_acc {m['sent_acc']:.4f} macroF1 {m['sent_macro_f1']:.4f} emg {m['emg_macro_f1']:.4f} urgRec {m['urgent_recall']:.4f} urgPrec {m['urgent_precision']:.4f} MAE {m['val_mae']:.3f}")
    print("VAL geometric:")
    for a in [0.1, 0.2, 0.3]:
        m = comb(a, a, a, "geo")
        print(f"  alpha={a:.1f} geo: sent_acc {m['sent_acc']:.4f} macroF1 {m['sent_macro_f1']:.4f} emg {m['emg_macro_f1']:.4f} urgRec {m['urgent_recall']:.4f} MAE {m['val_mae']:.3f}")

    # per-task best alpha on val (prob averaging, grid 0.00..0.50 step .025)
    best = {}
    for task in ["sent", "emg", "val"]:
        bestv = None
        for a in np.arange(0, 0.501, 0.025):
            if task == "sent": m = comb(a, 0, 0)
            elif task == "emg": m = comb(0, a, 0)
            else: m = comb(0, 0, a)
            key = {"sent": "sent_macro_f1", "emg": "emg_macro_f1", "val": "val_mae"}[task]
            score = m[key] if task != "val" else -m[key]
            if bestv is None or score > bestv[0]: bestv = (score, a, m)
        best[task] = bestv
        print(f"best val alpha {task}: {bestv[1]:.3f} ->", bestv[2])
    print("per-task best alphas:", {k: float(v[1]) for k, v in best.items()})

    # Evaluate the val-chosen fusion on TEST once (we already have test preds from eval_v5; reload via models)
    test_rows = [json.loads(l) for l in open(TEST, encoding="utf-8") if l.strip()]
    tt = [r["text"] for r in test_rows]
    smap = {"negative": 0, "positive": 1, "neutral": 2}; emap = {"normal": 0, "attention": 1, "urgent": 2}
    st = np.array([smap[r["sentiment"]] for r in test_rows]); et = np.array([emap[r["emergency"]] for r in test_rows]); vt = np.array([float(r["valence"]) for r in test_rows])
    S3t, E3t, V3t = get_preds("V3", tt); S5t, E5t, V5t = get_preds("V5C", tt)
    np.savez(os.path.join(HERE, "results", "preds_test_V3_V5C.npz"), S3=S3t, E3=E3t, V3=V3t, S5=S5t, E5=E5t, V5=V5t, s_true=st, e_true=et, v_true=vt)
    alpha_s = best["sent"][1]; alpha_e = best["emg"][1]; alpha_v = best["val"][1]
    P3s, P5s = softmax(S3t), softmax(S5t); P3e, P5e = softmax(E3t), softmax(E5t)
    Sf = alpha_s * P3s + (1 - alpha_s) * P5s; Ef = alpha_e * P3e + (1 - alpha_e) * P5e; Vf = alpha_v * V3t + (1 - alpha_v) * V5t
    from eval_v5 import calc as calc2
    print("\nTEST: V5-C alone:", json.dumps(calc2(st, et, vt, S5t, E5t, V5t), ensure_ascii=False))
    print("TEST: V3 alone   :", json.dumps(calc2(st, et, vt, S3t, E3t, V3t), ensure_ascii=False))
    # compute fused through softmax outputs as "probabilities" but calc expects logits for argmax only (valid) -> use log(Sf)
    print("TEST: val-chosen fusion:", json.dumps(calc2(st, et, vt, np.log(Sf + 1e-12), np.log(Ef + 1e-12), Vf), ensure_ascii=False))
    # on test: V3-only-correct samples that V5-C gets wrong; oracle
    print("\ntest sentiment only-V3-correct:", int(((sp3 == s_t) & (sp5 != s_t)).sum()) if False else "")
    sp3t, sp5t = S3t.argmax(-1), S5t.argmax(-1); ep3t, ep5t = E3t.argmax(-1), E5t.argmax(-1)
    print("TEST sentiment: only V3 correct", int(((sp3t == st) & (sp5t != st)).sum()), "only V5C", int(((sp3t != st) & (sp5t == st)).sum()))
    print("TEST emergency: only V3 correct", int(((ep3t == et) & (ep5t != et)).sum()), "only V5C", int(((ep3t != et) & (ep5t == et)).sum()))
    print("TEST urgent: V3 catches but V5C misses", int(((ep3t == 2) & (et == 2) & (ep5t != 2)).sum()), "| V5C catches but V3 misses", int(((ep5t == 2) & (et == 2) & (ep3t != 2)).sum()))
    print("TEST urgent-V3-only misses that are urgent:", int(((et == 2) & (ep3t != 2) & (ep5t == 2)).sum()))

if __name__ == "__main__":
    main()

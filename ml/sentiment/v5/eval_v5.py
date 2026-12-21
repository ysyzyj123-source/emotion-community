# -*- coding: utf-8 -*-
"""V5 最终评估：baseline V3 / V5-A / V5-B / V5-C。

数据：独立测试集800（held-out，仅最后评估一次）+ 旧 BERT Gold 308（看旧能力退化）
指标：sentiment acc/macro-F1、negative recall；emergency macro-F1、urgent recall/precision；
      valence MAE/RMSE/Pearson/Spearman。
"""
import os, sys, json, argparse
import numpy as np
import torch
from scipy.stats import spearmanr
from sklearn.metrics import accuracy_score, f1_score, recall_score, precision_score
from safetensors.torch import load_file
from transformers import BertConfig, AutoTokenizer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from train_v5 import MultiTaskBert, MultiTaskBertV5, load_v3_model, CKPT

BASE = os.path.normpath(os.path.join(HERE, "..", ".."))
TEST = os.path.join(BASE, "data", "类校园语料13400", "独立测试集800.jsonl")
GOLD = os.path.join(BASE, "data", "sentiment", "gold", "gold_test_bert_v3.jsonl")
RESDIR = os.path.join(HERE, "results")

SMAP = {"negative": 0, "positive": 1, "neutral": 2}
EMAP = {"normal": 0, "attention": 1, "urgent": 2}


def load_model(path, is_v3=False):
    tok = AutoTokenizer.from_pretrained(path)
    cfg = BertConfig.from_pretrained(path)
    if is_v3:
        m = load_v3_model(MultiTaskBert)
    else:
        sd = load_file(os.path.join(path, "model.safetensors"))
        cls = MultiTaskBertV5 if "log_vars" in sd else MultiTaskBert
        m = cls(cfg)
        miss, unex = m.load_state_dict(sd, strict=False)
        assert not miss and not unex, (miss[:3], unex[:3])
    m.eval()
    return tok, m


def predict(tok, m, texts, batch=32):
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    m.to(dev)
    S = []; E = []; V = []
    with torch.no_grad():
        for i in range(0, len(texts), batch):
            b = texts[i:i + batch]
            inp = tok(b, truncation=True, padding=True, max_length=128, return_tensors="pt")
            inp = {k: v.to(dev) for k, v in inp.items()}
            out = m(**inp)
            S.append(out["sentiment_logits"].float().cpu().numpy())
            E.append(out["emergency_logits"].float().cpu().numpy())
            V.append(out["valence"].float().cpu().numpy())
    return np.concatenate(S), np.concatenate(E), np.concatenate(V)


def calc(s_true, e_true, v_true, S, E, V):
    sp = S.argmax(-1); ep = E.argmax(-1)
    res = {
        "n": int(len(s_true)),
        "sentiment_acc": float(accuracy_score(s_true, sp)),
        "sentiment_macro_f1": float(f1_score(s_true, sp, average="macro")),
        "negative_recall": float(recall_score(s_true, sp, labels=[0], average=None)[0]),
        "negative_f1": float(f1_score(s_true, sp, labels=[0], average=None)[0]),
        "emergency_macro_f1": float(f1_score(e_true, ep, average="macro")),
        "urgent_recall": float(recall_score(e_true, ep, labels=[2], average=None)[0]),
        "urgent_precision": float(precision_score(e_true, ep, labels=[2], average=None)[0]),
        "urgent_f1": float(f1_score(e_true, ep, labels=[2], average=None)[0]),
        "attention_f1": float(f1_score(e_true, ep, labels=[1], average=None)[0]),
    }
    if v_true is not None:
        res["valence_mae"] = float(np.abs(V - v_true).mean())
        res["valence_rmse"] = float(np.sqrt(((V - v_true) ** 2).mean()))
        res["valence_pearson"] = float(np.corrcoef(V, v_true)[0, 1])
        res["valence_spearman"] = float(spearmanr(V, v_true).statistic)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(RESDIR, "eval_v5_results.json"))
    ap.add_argument("--skip-gold", action="store_true")
    args = ap.parse_args()

    test = [json.loads(l) for l in open(TEST, encoding="utf-8") if l.strip()]
    for r in test:
        r["s"] = SMAP[r["sentiment"]]; r["e"] = EMAP[r["emergency"]]; r["v"] = float(r["valence"])
    gold = [json.loads(l) for l in open(GOLD, encoding="utf-8") if l.strip()]
    for r in gold:
        r["s"] = SMAP[r["sentiment"]]; r["e"] = EMAP[r["emergency"]]

    models = [
        ("V3-baseline(5051 frozen)", CKPT, True),
        ("V5-A", os.path.join(BASE, "data", "models", "v5_experiments", "V5-A"), False),
        ("V5-B", os.path.join(BASE, "data", "models", "v5_experiments", "V5-B"), False),
        ("V5-C", os.path.join(BASE, "data", "models", "v5_experiments", "V5-C"), False),
    ]
    out = {}
    for name, path, is_v3 in models:
        if not os.path.exists(os.path.join(path, "model.safetensors")):
            print("SKIP (missing):", name); continue
        tok, m = load_model(path, is_v3=is_v3)
        S, E, V = predict(tok, m, [r["text"] for r in test])
        r_test = calc(np.array([r["s"] for r in test]), np.array([r["e"] for r in test]),
                      np.array([r["v"] for r in test]), S, E, V)
        r_gold = None
        if not args.skip_gold:
            Sg, Eg, _ = predict(tok, m, [r["text"] for r in gold])
            r_gold = calc(np.array([r["s"] for r in gold]), np.array([r["e"] for r in gold]), None, Sg, Eg, None)
        # save per-sample predictions for analysis
        tag = name.split("(")[0].strip().replace("-", "_").replace(" ", "_")
        os.makedirs(RESDIR, exist_ok=True)
        np.savez(os.path.join(RESDIR, f"preds_{tag}.npz"),
                 ids=np.array([r["id"] for r in test]),
                 s_true=np.array([r["s"] for r in test]), e_true=np.array([r["e"] for r in test]),
                 v_true=np.array([r["v"] for r in test]),
                 sp=S.argmax(-1), ep=E.argmax(-1), V=V,
                 S=S, E=E)
        out[name] = {"test800": r_test, "gold308": r_gold}
        print("\n==", name, "test800:")
        print(json.dumps(r_test, ensure_ascii=False))
        if r_gold: print("   gold308:", json.dumps(r_gold, ensure_ascii=False))
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    json.dump(out, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\nsaved", args.out)

    # compact markdown table
    lines = ["模型 | SentAcc | SentMacroF1 | NegRecall | EmgMacroF1 | UrgRecall | UrgPrec | ValMAE | ValRMSE | ValPearson"]
    for name, v in out.items():
        t = v["test800"]
        lines.append(f"{name} | {t['sentiment_acc']:.4f} | {t['sentiment_macro_f1']:.4f} | {t['negative_recall']:.4f} | "
                     f"{t['emergency_macro_f1']:.4f} | {t['urgent_recall']:.4f} | {t['urgent_precision']:.4f} | "
                     f"{t['valence_mae']:.4f} | {t['valence_rmse']:.4f} | {t['valence_pearson']:.4f}")
    md = "\n".join(lines)
    open(os.path.join(RESDIR, "eval_v5_table.md"), "w", encoding="utf-8").write(md)
    print("\n" + md)


if __name__ == "__main__":
    main()

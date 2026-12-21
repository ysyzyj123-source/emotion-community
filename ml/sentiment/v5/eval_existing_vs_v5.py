# -*- coding: utf-8 -*-
"""现有模型（V1 / V2 / V2-final / V3 线上 / V4 候选）与 V5-A/B/C 的同口径对比。

口径同 eval_v5：独立测试集800 + 旧 Gold308；三头直接 argmax，不叠加 5051 的阈值/规则/LLM 复核。
"""
import os, sys, json
import numpy as np
import torch
from safetensors.torch import load_file
from transformers import BertConfig, AutoTokenizer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from eval_v5 import predict, calc, TEST, GOLD, SMAP, EMAP, RESDIR
from train_v5 import MultiTaskBert, MultiTaskBertV5

BASE = os.path.normpath(os.path.join(HERE, "..", ".."))
MODELS_DIR = os.path.join(BASE, "data", "models")


def load_any(path):
    tok = AutoTokenizer.from_pretrained(path)
    cfg = BertConfig.from_pretrained(path)
    sd = load_file(os.path.join(path, "model.safetensors"))
    if any(k.endswith(".gamma") for k in sd):
        sd = {k[:-5] + "weight" if k.endswith(".gamma") else (k[:-4] + "bias" if k.endswith(".beta") else k): v
              for k, v in sd.items()}
    cls = MultiTaskBertV5 if "log_vars" in sd else MultiTaskBert
    m = cls(cfg)
    miss, unex = m.load_state_dict(sd, strict=False)
    assert not unex, unex[:3]
    assert not miss or set(miss) <= {"log_vars"}, miss[:3]
    m.eval()
    return tok, m


def main():
    test = [json.loads(l) for l in open(TEST, encoding="utf-8") if l.strip()]
    for r in test:
        r["s"] = SMAP[r["sentiment"]]; r["e"] = EMAP[r["emergency"]]; r["v"] = float(r["valence"])
    gold = [json.loads(l) for l in open(GOLD, encoding="utf-8") if l.strip()]
    for r in gold:
        r["s"] = SMAP[r["sentiment"]]; r["e"] = EMAP[r["emergency"]]

    models = [
        ("V1 multitask_bert", os.path.join(MODELS_DIR, "multitask_bert")),
        ("V2 multitask_bert_v2", os.path.join(MODELS_DIR, "multitask_bert_v2")),
        ("V2-final (前线上/回滚)", os.path.join(MODELS_DIR, "multitask_bert_v2_final")),
        ("V3 (现线上 5051 权重)", os.path.join(MODELS_DIR, "multitask_bert_v3_multidomain")),
        ("V4-candidate (原升级候选)", os.path.join(MODELS_DIR, "multitask_bert_v4_candidate")),
        ("V5-A", os.path.join(MODELS_DIR, "v5_experiments", "V5-A")),
        ("V5-B", os.path.join(MODELS_DIR, "v5_experiments", "V5-B")),
        ("V5-C", os.path.join(MODELS_DIR, "v5_experiments", "V5-C")),
    ]
    out = {}
    for name, path in models:
        tok, m = load_any(path)
        S, E, V = predict(tok, m, [r["text"] for r in test])
        r_test = calc(np.array([r["s"] for r in test]), np.array([r["e"] for r in test]),
                      np.array([r["v"] for r in test]), S, E, V)
        Sg, Eg, _ = predict(tok, m, [r["text"] for r in gold])
        r_gold = calc(np.array([r["s"] for r in gold]), np.array([r["e"] for r in gold]), None, Sg, Eg, None)
        out[name] = {"test800": r_test, "gold308": r_gold}
        print("\n==", name)
        print("  test800:", json.dumps(r_test, ensure_ascii=False))
        print("  gold308:", json.dumps(r_gold, ensure_ascii=False))

    json.dump(out, open(os.path.join(RESDIR, "eval_existing_vs_v5.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    def row(name, t):
        return (f"| {name} | {t['sentiment_acc']*100:.2f} | {t['sentiment_macro_f1']:.4f} | {t['negative_recall']*100:.2f} | "
                f"{t['emergency_macro_f1']:.4f} | {t['urgent_recall']*100:.2f} | {t['urgent_precision']*100:.2f} | "
                f"{t['valence_mae']:.4f} | {t['valence_pearson']:.4f} |")

    lines = ["| 模型 | SentAcc% | SentMacroF1 | NegRecall% | EmgMacroF1 | UrgRecall% | UrgPrec% | ValMAE | ValPearson |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name, _ in models:
        lines.append(row(name, out[name]["test800"]))
    md = "# 现有模型 vs V5（独立测试集800，裸模型 argmax）\n\n" + "\n".join(lines)
    open(os.path.join(RESDIR, "existing_vs_v5_table.md"), "w", encoding="utf-8").write(md)
    print("\n" + "\n".join(lines))
    print("\nsaved", os.path.join(RESDIR, "eval_existing_vs_v5.json"))


if __name__ == "__main__":
    main()

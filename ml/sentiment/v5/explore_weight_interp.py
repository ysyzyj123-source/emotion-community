# -*- coding: utf-8 -*-
"""权重空间插值探索：θ_α = α·θ_V3 + (1-α)·θ_V5C（WiSE-FT / model soup 思路）。
验证集选 α；若有希望再在 test800 上确认一次（探索性）。"""
import os, sys, json
import numpy as np
import torch
from safetensors.torch import load_file
from transformers import AutoTokenizer, BertConfig

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from eval_v5 import predict, calc
from train_v5 import MultiTaskBert, CKPT, load_v3_model

BASE = os.path.normpath(os.path.join(HERE, "..", ".."))
VAL = os.path.join(HERE, "data", "new_val.jsonl")
TEST = os.path.join(BASE, "data", "类校园语料13400", "独立测试集800.jsonl")
V5C = os.path.join(BASE, "data", "models", "v5_experiments", "V5-C")
h2 = 0.0


def remap(sd):
    return {k[:-5] + "weight" if k.endswith(".gamma") else (k[:-4] + "bias" if k.endswith(".beta") else k): v for k, v in sd.items()}


def get_data():
    rows = [json.loads(l) for l in open(VAL, encoding="utf-8") if l.strip()]
    return ([r["text"] for r in rows], np.array([r["sentiment"] for r in rows]),
            np.array([r["emergency"] for r in rows]), np.array([r["valence"] for r in rows], dtype=float))
    # note: VAL rows sentiment/emergency are already int in v5 data


def main():
    rows = [json.loads(l) for l in open(VAL, encoding="utf-8") if l.strip()]
    texts = [r["text"] for r in rows]
    s_t = np.array([r["sentiment"] for r in rows]); e_t = np.array([r["emergency"] for r in rows]); v_t = np.array([r["valence"] for r in rows], dtype=float)
    sd3 = remap(load_file(os.path.join(CKPT, "model.safetensors")))
    sd5 = load_file(os.path.join(V5C, "model.safetensors"))
    sd5.pop("log_vars", None)
    assert set(sd3) == set(sd5), (set(sd3) ^ set(sd5))
    tok = AutoTokenizer.from_pretrained(CKPT)
    cfg = BertConfig.from_pretrained(CKPT)
    dev = "cuda" if torch.cuda.is_available() else "cpu"

    results = {}
    for a in [0.0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.7, 1.0]:
        sd = {k: a * sd3[k].float() + (1 - a) * sd5[k].float() for k in sd3}
        m = MultiTaskBert(cfg); m.load_state_dict(sd, strict=True); m.eval(); m.to(dev)
        S, E, V = predict(tok, m, texts)
        r = calc(s_t, e_t, v_t, S, E, V)
        results[a] = r
        print(f"alpha={a:.2f} (V3权重占比): sent_acc {r['sentiment_acc']:.4f} macroF1 {r['sentiment_macro_f1']:.4f} | emg_macro {r['emergency_macro_f1']:.4f} urgRec {r['urgent_recall']:.4f} urgPrec {r['urgent_precision']:.4f} | MAE {r['valence_mae']:.3f} pearson {r['valence_pearson']:.4f}", flush=True)

    # 找验证集上各指标最优 alpha
    keys = ["sentiment_acc", "sentiment_macro_f1", "emergency_macro_f1", "urgent_recall", "valence_mae"]
    for k in keys:
        best_a = max(results, key=lambda x: results[x][k] if k != "valence_mae" else -results[x][k])
        print("best val", k, "alpha", best_a, results[best_a][k])
    json.dump({str(a): r for a, r in results.items()}, open(os.path.join(HERE, "results", "weight_interp_val.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # 再看 test（探索性，仅供参考）：候选 α 取验证集综合较优者（sent_macro_f1 与 emg_macro_f1 的折中）
    # 选 alpha：val 上 sent_macro_f1 最高，且 emg_macro_f1 不低于 V5-C
    cand = max([a for a in results if a > 0 and results[a]["emergency_macro_f1"] >= results[0.0]["emergency_macro_f1"]],
               key=lambda a: results[a]["sentiment_macro_f1"], default=None)
    print("candidate alpha by val (emg no worse, max sent macro):", cand)
    test = [json.loads(l) for l in open(TEST, encoding="utf-8") if l.strip()]
    smap = {"negative": 0, "positive": 1, "neutral": 2}; emap = {"normal": 0, "attention": 1, "urgent": 2}
    tt = [r["text"] for r in test]; st = np.array([smap[r["sentiment"]] for r in test]); et = np.array([emap[r["emergency"]] for r in test]); vt = np.array([float(r["valence"]) for r in test])
    out = {}
    for a in [0.0, cand] if cand else [0.0]:
        sd = {k: a * sd3[k].float() + (1 - a) * sd5[k].float() for k in sd3}
        m = MultiTaskBert(cfg); m.load_state_dict(sd, strict=True); m.eval(); m.to(dev)
        S, E, V = predict(tok, m, tt)
        out[str(a)] = calc(st, et, vt, S, E, V)
        print("TEST alpha", a, json.dumps(out[str(a)], ensure_ascii=False))
    json.dump(out, open(os.path.join(HERE, "results", "weight_interp_test.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

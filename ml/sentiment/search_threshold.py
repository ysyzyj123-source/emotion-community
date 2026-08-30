# -*- coding: utf-8 -*-
"""⑨ 在 risk_val + boundary_val 上搜索 URGENT/ATTENTION 阈值。
优先: UrgentRecall>=0.95 & UrgentPrec>=0.95；再选 EmgMacroF1 最大；再 FP 最少。
"""
import os, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
import torch
from transformers import AutoTokenizer, BertConfig
from sklearn.metrics import f1_score, recall_score, precision_score
import sys
sys.path.insert(0, os.path.dirname(__file__))
from model import MultiTaskBert

BASE = os.path.join(os.path.dirname(__file__), "..")
DATA = os.path.join(BASE, "data", "sentiment")
MODEL = os.path.join(BASE, "data", "models", "multitask_bert_v2_final")
_EMG_MAP = {"正常": 0, "关注": 1, "紧急": 2, "normal": 0, "attention": 1, "urgent": 2}


def load_rows(path):
    rows = []
    if not os.path.exists(path):
        return rows
    for l in open(path, encoding="utf-8"):
        if not l.strip():
            continue
        r = json.loads(l)
        e = r.get("emergency")
        e = _EMG_MAP.get(e, 0) if isinstance(e, str) else (int(e) if e is not None else 0)
        rows.append({"text": r["text"], "emergency": e})
    return rows


def main():
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(MODEL)
    model = MultiTaskBert.from_pretrained(MODEL, config=BertConfig.from_pretrained(MODEL)).to(dev).eval()

    risk_val = load_rows(os.path.join(DATA, "risk", "risk_val.jsonl"))
    bval = load_rows(os.path.join(DATA, "risk", "boundary_val.jsonl"))
    val_rows = risk_val + bval
    print(f"校准集: risk_val={len(risk_val)} boundary_val={len(bval)} 共{len(val_rows)}")

    # 预计算每个样本的 3 个紧急概率
    probs = []
    truth = []
    with torch.no_grad():
        for r in val_rows:
            inp = tok(r["text"], truncation=True, padding="max_length", max_length=128, return_tensors="pt")
            inp = {k: v.to(dev) for k, v in inp.items()}
            out = model(**inp)
            p = torch.softmax(out["emergency_logits"][0], dim=-1)
            probs.append([float(p[0]), float(p[1]), float(p[2])])
            truth.append(r["emergency"])

    # 搜索
    best = None
    for ut in [round(0.50 + i*0.01, 2) for i in range(50)]:   # 0.50-0.99
        for at in [round(0.40 + i*0.01, 2) for i in range(51)]: # 0.40-0.90
            preds = []
            for pn, pa, pu in probs:
                if pu >= ut:
                    preds.append(2)
                elif pa >= at:
                    preds.append(1)
                else:
                    preds.append(0)
            ur = recall_score(truth, preds, labels=[2], average="macro") if 2 in truth else 0.0
            up = precision_score(truth, preds, labels=[2], average="macro") if 2 in preds else 0.0
            if not (ur >= 0.95 and up >= 0.95):
                continue
            emf = f1_score(truth, preds, average="macro")
            # FP 统计：normal/attention 被误判为 urgent
            n2u = sum(1 for t, pr in zip(truth, preds) if t in (0, 1) and pr == 2)
            a2u = sum(1 for t, pr in zip(truth, preds) if t == 1 and pr == 2)
            cand = (emf, -n2u, -a2u, ut, at, ur, up)
            if best is None or cand[:3] > best[:3]:
                best = cand[:5] + (ur, up)
    if best:
        print(f"最佳: URGENT_THRESHOLD={best[3]} ATTENTION_THRESHOLD={best[4]} "
              f"EmgMacroF1={best[0]:.3f} UrgentRecall={best[5]:.3f} UrgentPrec={best[6]:.3f} "
              f"Normal/Attn->Urgent FP={-best[1]}")


if __name__ == "__main__":
    main()

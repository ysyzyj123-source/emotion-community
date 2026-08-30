# -*- coding: utf-8 -*-
"""评估 multitask_bert_v2 模型：sentiment/emergency/valence + 各类指标。"""
import os, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
import torch
from transformers import AutoTokenizer, BertConfig
from sklearn.metrics import f1_score, recall_score, precision_score, confusion_matrix
import sys
sys.path.insert(0, os.path.dirname(__file__))
from model import MultiTaskBert

BASE = os.path.join(os.path.dirname(__file__), "..")
DATA = os.path.join(BASE, "data", "sentiment")
MODEL = os.path.join(BASE, "data", "models", "multitask_bert_v2_final")

_EMG_MAP = {"正常": 0, "关注": 1, "紧急": 2, "normal": 0, "attention": 1, "urgent": 2}


def norm_rows(path):
    rows = []
    if not os.path.exists(path):
        return rows
    for l in open(path, encoding="utf-8"):
        if not l.strip():
            continue
        r = json.loads(l)
        text = r.get("text", "")
        s = r.get("sentiment")
        if s is None and "label" in r:
            s = r["label"]
        if s is None:
            s = 2
        emg = r.get("emergency")
        e = _EMG_MAP.get(emg, 0) if isinstance(emg, str) else (int(emg) if emg is not None else 0)
        rows.append({"text": text, "sentiment": int(s), "emergency": e})
    return rows


def eval_set(path, tokenizer, model, device, has_risk=False):
    rows = norm_rows(path)
    if not rows:
        print(f"  {os.path.basename(path)}: 空/缺失")
        return
    ys, ye, ps, pe = [], [], [], []
    with torch.no_grad():
        for r in rows:
            if not r["text"]:
                continue
            inp = tokenizer(r["text"], truncation=True, padding="max_length", max_length=128, return_tensors="pt")
            inp = {k: v.to(device) for k, v in inp.items()}
            out = model(**inp)
            ps.append(int(torch.argmax(out["sentiment_logits"][0])))
            pe.append(int(torch.argmax(out["emergency_logits"][0])))
            ys.append(r["sentiment"])
            ye.append(r["emergency"])
    if not ys:
        return
    # sentiment 指标
    sm = f1_score(ys, ps, average="macro") if len(set(ys)) > 1 else 0.0
    # emergency 指标（focus urgent）
    em = f1_score(ye, pe, average="macro") if len(set(ye)) > 1 else 0.0
    ur = recall_score(ye, pe, labels=[2], average="macro") if 2 in ye else 0.0
    up = precision_score(ye, pe, labels=[2], average="macro") if 2 in pe else 0.0
    print(f"  {os.path.basename(path)}: n={len(ys)} | SentMacroF1={sm:.3f} | EmgMacroF1={em:.3f} | UrgentRecall={ur:.3f} | UrgentPrec={up:.3f}")


def main():
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(MODEL)
    cfg = BertConfig.from_pretrained(MODEL)
    model = MultiTaskBert.from_pretrained(MODEL, config=cfg).to(device)
    model.eval()
    print(f"评估模型: {MODEL}, 设备: {device}")

    for label, rel in [
        ("campus_val", "eval/campus_val.jsonl"),
        ("synthetic/test", "synthetic/test.jsonl"),
        ("synthetic/hard_test", "synthetic/hard_test.jsonl"),
        ("risk_test", "risk/risk_test.jsonl"),
        ("risk_hard_test", "risk/risk_hard_test.jsonl"),
    ]:
        eval_set(os.path.join(DATA, rel), tok, model, device)


if __name__ == "__main__":
    main()

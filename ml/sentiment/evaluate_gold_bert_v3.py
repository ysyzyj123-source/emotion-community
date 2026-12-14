# -*- coding: utf-8 -*-
"""在同一份清洗后的 Gold 集比较 V3 和 V4，不调用外部复核。"""
import os, sys, io, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, os.path.dirname(__file__))
import torch
import server  # 复用 5051 的处理函数与常量

BASE = os.path.join(os.path.dirname(__file__), "..")
GOLD = os.path.join(BASE, "data", "upgrade", "sentiment_gold.jsonl")

# 标签映射：server.SENT_LABELS=["负向","正向","中性"] idx 0,1,2；EMG_LABELS=["正常","关注","紧急"] idx 0,1,2
SENT_IDX = {"negative": 0, "positive": 1, "neutral": 2}
EMG_IDX = {"normal": 0, "attention": 1, "urgent": 2}


def predict_online(text):
    result = server.infer(text)
    return server.SENT_LABELS.index(result["sentiment"]), server.EMG_LABELS.index(result["emergency"])


def main():
    server.load_model()
    rows = [json.loads(l) for l in open(GOLD, encoding='utf-8') if l.strip()]
    y_sent_true, y_sent_pred = [], []
    y_emg_true, y_emg_pred = [], []
    errors = []
    calibration = []
    for r in rows:
        result = server.infer(r["text"])
        s_idx = server.SENT_LABELS.index(result["sentiment"])
        e_idx = server.EMG_LABELS.index(result["emergency"])
        if result["window_count"]:
            calibration.append((result["emergency_probs"]["紧急"], int(r["emergency"] == "urgent")))
        y_sent_true.append(SENT_IDX[r["sentiment"]])
        y_sent_pred.append(s_idx)
        y_emg_true.append(EMG_IDX[r["emergency"]])
        y_emg_pred.append(e_idx)
        if s_idx != SENT_IDX[r["sentiment"]] or e_idx != EMG_IDX[r["emergency"]]:
            errors.append({
                "text": r["text"], "scene": r["scene"],
                "sent": (r["sentiment"], server.SENT_LABELS[s_idx]),
                "emg": (r["emergency"], server.EMG_LABELS[e_idx]),
            })

    from sklearn.metrics import accuracy_score, f1_score, recall_score, precision_score

    sent_acc = accuracy_score(y_sent_true, y_sent_pred)
    sent_mf1 = f1_score(y_sent_true, y_sent_pred, average="macro")
    neg_recall = recall_score(y_sent_true, y_sent_pred, labels=[0], average=None)[0]
    emg_mf1 = f1_score(y_emg_true, y_emg_pred, average="macro")
    urg_recall = recall_score(y_emg_true, y_emg_pred, labels=[2], average=None)[0]
    urg_prec = precision_score(y_emg_true, y_emg_pred, labels=[2], average=None)[0]

    print(f"==== {server.MODEL_VERSION} GOLD TEST {len(rows)} 条 ====")
    if calibration:
        n = len(calibration)
        brier = sum((p-y)**2 for p,y in calibration) / n
        ece = sum(abs(sum(p-y for p,y in calibration if min(int(p*10),9)==i)) for i in range(10)) / n
        print(f"Urgent probability (model windows only) n={n} Brier={brier:.4f} ECE10={ece:.4f}")
    print(f"Sentiment Accuracy = {sent_acc:.4f}")
    print(f"Sentiment Macro-F1  = {sent_mf1:.4f}")
    print(f"Negative Recall     = {neg_recall:.4f}")
    print(f"Emergency Macro-F1  = {emg_mf1:.4f}")
    print(f"Urgent Recall       = {urg_recall:.4f}")
    print(f"Urgent Precision    = {urg_prec:.4f}")
    print("\nSentiment 各类:")
    for i, l in enumerate(server.SENT_LABELS):
        n = y_sent_true.count(i)
        f = f1_score(y_sent_true, y_sent_pred, labels=[i], average=None)[0]
        r = recall_score(y_sent_true, y_sent_pred, labels=[i], average=None)[0]
        p = precision_score(y_sent_true, y_sent_pred, labels=[i], average=None)[0]
        print(f"  {l}: P={p:.3f} R={r:.3f} F1={f:.3f} (n={n})")
    print("\nEmergency 各类:")
    for i, l in enumerate(server.EMG_LABELS):
        n = y_emg_true.count(i)
        f = f1_score(y_emg_true, y_emg_pred, labels=[i], average=None)[0]
        r = recall_score(y_emg_true, y_emg_pred, labels=[i], average=None)[0]
        p = precision_score(y_emg_true, y_emg_pred, labels=[i], average=None)[0]
        print(f"  {l}: P={p:.3f} R={r:.3f} F1={f:.3f} (n={n})")
    print(f"\n错误数: {len(errors)} / {len(rows)}")
    print("\n错误明细（按场景分组，仅记录分析）:")
    from collections import defaultdict
    by_scene = defaultdict(list)
    for e in errors:
        by_scene[e["scene"]].append(e)
    for scene, lst in by_scene.items():
        print(f"--- {scene} ({len(lst)}) ---")
        for e in lst:
            print(f"  sent {e['sent'][0]}->{e['sent'][1]} emg {e['emg'][0]}->{e['emg'][1]} | {e['text'][:40]}")


if __name__ == "__main__":
    main()

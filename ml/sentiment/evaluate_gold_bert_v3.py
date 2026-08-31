# -*- coding: utf-8 -*-
"""BERT V3 最终 Gold Test 评估（独立人工数据集 308 条，未参与 V3 设计）。

评测对象：5051 确定性完整链路（clean_and_detect 预处理 + 模型前向 + 三级阈值 + 分级校准 valence）。
- 不调大模型复核（LLM 为外部非确定性，且会写回纠错库污染数据；本测试只验收 V3 模型 + 配置）。
- 测试完不再根据 Gold 调模型。

指标：Sentiment Accuracy / Macro-F1 / Negative Recall
      Emergency Macro-F1 / Urgent Recall / Urgent Precision
"""
import os, sys, io, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, os.path.dirname(__file__))
import torch
import server  # 复用 5051 的处理函数与常量

BASE = os.path.join(os.path.dirname(__file__), "..")
GOLD = os.path.join(BASE, "data", "sentiment", "gold", "gold_test_bert_v3.jsonl")

# 标签映射：server.SENT_LABELS=["负向","正向","中性"] idx 0,1,2；EMG_LABELS=["正常","关注","紧急"] idx 0,1,2
SENT_IDX = {"negative": 0, "positive": 1, "neutral": 2}
EMG_IDX = {"normal": 0, "attention": 1, "urgent": 2}


def predict_online(text):
    """复刻 5051 /predict 的确定性链路（不含大模型复核）。"""
    cleaned, is_noisy = server.clean_and_detect(text)
    if is_noisy:
        return 2, 0  # 中性/正常
    text = server.trunk_long_text(text)
    inputs = server.tokenizer(text, truncation=True, padding=True, max_length=128, return_tensors="pt")
    inputs = {k: v.to(server.device) for k, v in inputs.items()}
    with torch.no_grad():
        out = server.model(**inputs)
    sent_probs = torch.softmax(out["sentiment_logits"][0], dim=-1)
    emg_probs = torch.softmax(out["emergency_logits"][0], dim=-1)
    valence = out["valence"][0].item()

    sent_idx = int(torch.argmax(sent_probs))
    if float(sent_probs.max()) < server.SENT_CONF_THRESHOLD:
        sent_idx = 2  # 中性

    p_normal, p_attention, p_urgent = (float(emg_probs[0]), float(emg_probs[1]), float(emg_probs[2]))
    if p_urgent >= server.URGENT_THRESHOLD:
        emg_idx = 2
    elif p_attention >= server.ATTENTION_THRESHOLD:
        emg_idx = 1
    else:
        emg_idx = 0
    risk_hit = bool(server.HIGH_RISK_WORDS and any(w in text for w in server.HIGH_RISK_WORDS))
    if risk_hit and emg_idx == 0:
        emg_idx = 1  # 高危词保守抬到关注
    # 分级校准 valence（确定性）
    server.calibrate_valence(text, server.SENT_LABELS[sent_idx], server.EMG_LABELS[emg_idx], valence)
    return sent_idx, emg_idx


def main():
    server.load_model()
    rows = [json.loads(l) for l in open(GOLD, encoding='utf-8') if l.strip()]
    y_sent_true, y_sent_pred = [], []
    y_emg_true, y_emg_pred = [], []
    errors = []
    for r in rows:
        s_idx, e_idx = predict_online(r["text"])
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

    print(f"==== BERT V3 GOLD TEST {len(rows)} 条 ====")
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

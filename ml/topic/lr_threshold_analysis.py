# -*- coding: utf-8 -*-
"""LR 在 corrected Dev 上的 top1/gap 分布 + 阈值扫描。
统计 correct/wrong 分布，扫描 top1/gap 阈值看 uncertain/wrong capture/false uncertain/confident accuracy。"""
import os, sys, io, json
import numpy as np
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "topic"))
from fusion_classifier import _semantic_scores

BASE = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
HUMAN = os.path.join(BASE, "sentiment", "人工训练数据")
dev = [json.loads(l) for l in open(os.path.join(HUMAN, "topic_human_dev.jsonl"), encoding='utf-8') if l.strip()]

data = []  # (true, top1_cat, top1_prob, gap)
for r in dev:
    s = _semantic_scores(r["text"])
    order = sorted(s.items(), key=lambda x: -x[1])
    top1, p1 = order[0]
    p2 = order[1][1]
    data.append((r["primary_category"], top1, p1, p1 - p2))

correct = [d for d in data if d[0] == d[1]]
wrong = [d for d in data if d[0] != d[1]]
print(f"总={len(data)} correct={len(correct)} wrong={len(wrong)}")

def stats(arr, key):
    vals = sorted(x[key] for x in arr)
    if not vals: return "N/A"
    import statistics
    return f"mean={np.mean(vals):.3f} med={np.median(vals):.3f} P10={np.percentile(vals,10):.3f} P25={np.percentile(vals,25):.3f} P75={np.percentile(vals,75):.3f}"

# 需要把 data 项转成 {prob:..., gap:...}
c_objs = [{"prob": d[2], "gap": d[3]} for d in correct]
w_objs = [{"prob": d[2], "gap": d[3]} for d in wrong]
print("\n=== Correct samples ===")
print("top1 prob:", stats(c_objs, "prob"))
print("gap:", stats(c_objs, "gap"))
print("\n=== Wrong samples ===")
print("top1 prob:", stats(w_objs, "prob"))
print("gap:", stats(w_objs, "gap"))

# 阈值扫描
print("\n=== 阈值扫描 ===")
print(f"{'cond':<28} {'uncertain_rate':>12} {'unc_acc':>8} {'conf_acc':>9} {'wrong_cap':>10} {'false_unc':>9}")
for prob_th in [0.45, 0.50, 0.55, 0.60]:
    for gap_th in [0.05, 0.08, 0.10, 0.15, 0.20]:
        unc = [d for d in data if d[2] < prob_th or d[3] < gap_th]
        conf = [d for d in data if d[2] >= prob_th and d[3] >= gap_th]
        unc_rate = len(unc)/len(data)
        unc_acc = sum(1 for d in unc if d[0]==d[1])/len(unc) if unc else 0
        conf_acc = sum(1 for d in conf if d[0]==d[1])/len(conf) if conf else 0
        wrong_cap = sum(1 for d in unc if d[0]!=d[1])/len(wrong) if wrong else 0
        false_unc = sum(1 for d in unc if d[0]==d[1])/len(correct) if correct else 0
        print(f"top1<{prob_th} or gap<{gap_th:<5} {unc_rate:>12.3f} {unc_acc:>8.3f} {conf_acc:>9.3f} {wrong_cap:>10.3f} {false_unc:>9.3f}")

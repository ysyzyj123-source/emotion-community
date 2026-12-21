# -*- coding: utf-8 -*-
"""Generate shard manifest for 类校园语料10000 (12 categories, sentiment & emergency quotas)."""
import json, math, os

OUT = os.path.join(os.path.dirname(__file__), "_shards", "manifest.json")

# name, total, sentiment%(negative,neutral,positive), emergency%(normal,attention,urgent)
CATS = [
    ("学业", 1300, (55, 30, 15), (86.0, 12.5, 1.5)),
    ("恋爱", 1000, (55, 25, 20), (86.0, 12.0, 2.0)),
    ("求职", 900, (55, 30, 15), (88.0, 11.0, 1.0)),
    ("游戏", 700, (50, 38, 12), (93.0, 7.0, 0.0)),
    ("家庭", 700, (55, 25, 20), (84.0, 14.0, 2.0)),
    ("心理", 1100, (80, 10, 10), (68.0, 27.0, 5.0)),
    ("求助", 900, (50, 35, 15), (78.0, 18.0, 4.0)),
    ("找搭子", 800, (10, 80, 10), (100.0, 0.0, 0.0)),
    ("失物招领", 600, (35, 55, 10), (95.0, 5.0, 0.0)),
    ("市场", 700, (10, 80, 10), (100.0, 0.0, 0.0)),
    ("闲聊", 700, (40, 45, 15), (94.0, 6.0, 0.0)),
    ("生活", 1000, (30, 50, 20), (90.0, 10.0, 0.0)),
]

def apportion(total, sizes):
    """Largest remainder allocation of total across sizes."""
    s = sum(sizes)
    raw = [total * x / s for x in sizes]
    floors = [int(x) for x in raw]
    rem = total - sum(floors)
    order = sorted(range(len(sizes)), key=lambda i: raw[i] - floors[i], reverse=True)
    for i in order[:rem]:
        floors[i] += 1
    return floors

shards = []
sid = 1
for name, total, sent_pct, emg_pct in CATS:
    k = math.ceil(total / 260)
    base = total // k
    sizes = [base] * k
    for i in range(total - base * k):
        sizes[i] += 1
    neg_n = round(total * sent_pct[0] / 100)
    pos_n = round(total * sent_pct[2] / 100)
    neu_n = total - neg_n - pos_n
    norm_n = round(total * emg_pct[0] / 100)
    att_n = round(total * emg_pct[1] / 100)
    urg_n = total - norm_n - att_n
    ns = apportion(neg_n, sizes); ps = apportion(pos_n, sizes)
    us = [sizes[i] - ns[i] - ps[i] for i in range(k)]      # residual -> sums exactly to count
    ats = apportion(att_n, sizes); ugs = apportion(urg_n, sizes)
    ons = [sizes[i] - ats[i] - ugs[i] for i in range(k)]   # residual -> sums exactly to count
    for i in range(k):
        shards.append({
            "id": f"S{sid:02d}",
            "category": name,
            "count": sizes[i],
            "sentiment": {"negative": ns[i], "neutral": us[i], "positive": ps[i]},
            "emergency": {"normal": ons[i], "attention": ats[i], "urgent": ugs[i]},
        })
        sid += 1

manifest = {"total": sum(s["count"] for s in shards), "shard_count": len(shards), "shards": shards}
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(manifest, f, ensure_ascii=False, indent=1)

print("total", manifest["total"], "shards", len(shards))
from collections import defaultdict
agg_s = defaultdict(int); agg_e = defaultdict(int); agg_c = defaultdict(int)
for s in shards:
    for k, v in s["sentiment"].items(): agg_s[k] += v
    for k, v in s["emergency"].items(): agg_e[k] += v
    agg_c[s["category"]] += s["count"]
print("sentiment", dict(agg_s)); print("emergency", dict(agg_e)); print("category", dict(agg_c))
print("sample shard:", shards[0], shards[-1])

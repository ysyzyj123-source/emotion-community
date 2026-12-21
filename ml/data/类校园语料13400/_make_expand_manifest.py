# -*- coding: utf-8 -*-
"""生成 类校园语料13400 的扩充 3000 条分片 manifest（20 分片）+ 7 项特征配额。"""

COMBOS = ["NN", "NA", "NU", "ZN", "ZA", "ZU", "PN", "PA"]
CMAP = {
    "NN": ("negative", "normal"), "NA": ("negative", "attention"), "NU": ("negative", "urgent"),
    "ZN": ("neutral", "normal"), "ZA": ("neutral", "attention"), "ZU": ("neutral", "urgent"),
    "PN": ("positive", "normal"), "PA": ("positive", "attention"),
}
# (NN, NA, NU, ZN, ZA, ZU, PN, PA) —— 满足用户给定的两张边际表
M = {
    "学业": [30, 85, 30, 10, 10, 1, 182, 2],
    "恋爱": [20, 90, 50, 5, 10, 3, 118, 4],
    "求职": [20, 55, 5, 10, 8, 0, 202, 0],
    "游戏": [20, 25, 0, 10, 0, 0, 95, 0],
    "家庭": [10, 60, 50, 5, 15, 2, 104, 4],
    "心理": [5, 150, 170, 0, 15, 5, 45, 10],
    "求助": [10, 95, 110, 5, 30, 8, 84, 8],
    "找搭子": [5, 5, 0, 10, 0, 0, 130, 0],
    "失物招领": [5, 5, 0, 10, 0, 0, 80, 0],
    "市场": [5, 0, 0, 5, 0, 0, 90, 0],
    "闲聊": [10, 15, 0, 5, 3, 0, 217, 0],
    "生活": [10, 35, 15, 5, 9, 1, 223, 2],
}
SHARD_SIZES = {
    "学业": [175, 175], "恋爱": [150, 150], "求职": [150, 150], "游戏": [150],
    "家庭": [125, 125], "心理": [200, 200], "求助": [175, 175], "找搭子": [150],
    "失物招领": [100], "市场": [100], "闲聊": [125, 125], "生活": [150, 150],
}
# 特征总量目标（可重叠）：recovery 500, sarcasm 200, slang 300, hyperbole 200,
# mixed 300, implicit_risk 300, positive_feedback 400
FEAT_TARGET = {"recovery": 500, "sarcasm": 200, "slang": 300, "hyperbole": 200,
               "mixed": 300, "implicit_risk": 300, "positive_feedback": 400}
# 按 combo 分配（每条记录可标多个；此处按不重叠方式分配，容量检查见 assert）
FEAT_BY_COMBO = {
    "PN": {"recovery": 500, "slang": 130, "mixed": 60, "positive_feedback": 400},
    "NA": {"sarcasm": 150, "slang": 100, "hyperbole": 120, "mixed": 100, "implicit_risk": 50},
    "NN": {"sarcasm": 50, "slang": 20, "hyperbole": 80},
    "NU": {"slang": 20, "implicit_risk": 230},
    "ZA": {"slang": 20, "mixed": 60},
    "ZN": {"slang": 10, "mixed": 50},
    "PA": {"mixed": 30},
    "ZU": {"implicit_risk": 20},
}

def apportion(total, weights):
    """Largest remainder allocation; returns list sum=total."""
    if total <= 0:
        return [0] * len(weights)
    s = sum(weights)
    if s <= 0:
        raise ValueError("no weight")
    raw = [total * w / s for w in weights]
    fl = [int(x) for x in raw]
    rem = total - sum(fl)
    order = sorted(range(len(weights)), key=lambda i: raw[i] - fl[i], reverse=True)
    for i in order[:rem]:
        fl[i] += 1
    return fl

def main():
    # validate global margins
    colsum = [sum(M[c][j] for c in M) for j in range(8)]
    assert colsum == [150, 620, 430, 80, 100, 20, 1570, 30], colsum
    assert sum(colsum) == 3000
    for c, row in M.items():
        assert sum(row) == sum(SHARD_SIZES[c]), (c, sum(row), sum(SHARD_SIZES[c]))
        for j, cb in enumerate(COMBOS):
            pass
    for cb in COMBOS:
        assert sum(v for v in FEAT_BY_COMBO.get(cb, {}).values()) <= sum(M[c][COMBOS.index(cb)] for c in M)
    for f, tgt in FEAT_TARGET.items():
        s = sum(FEAT_BY_COMBO.get(cb, {}).get(f, 0) for cb in COMBOS)
        assert s == tgt, (f, s, tgt)

    shards = []
    sid = 1
    for cat in M:
        sizes = SHARD_SIZES[cat]
        # per combo counts per shard
        combos_per_shard = []
        for i in range(len(sizes)):
            combos_per_shard.append({cb: 0 for cb in COMBOS})
        for j, cb in enumerate(COMBOS):
            amt = M[cat][j]
            if amt == 0:
                continue
            alloc = apportion(amt, sizes)
            for i, a in enumerate(alloc):
                combos_per_shard[i][cb] = a
        # 独立最大余数取整后，每片 combo 之和可能 ±1：在片间移动最大 combo 的 1 条调平（全局不变）
        if len(sizes) == 2:
            diff = sizes[0] - sum(combos_per_shard[0].values())
            donor, recv = (1, 0) if diff > 0 else (0, 1)
            need = abs(diff)
            for cb in sorted(COMBOS, key=lambda c: -combos_per_shard[donor][c]):
                while need > 0 and combos_per_shard[donor][cb] > 0:
                    combos_per_shard[donor][cb] -= 1
                    combos_per_shard[recv][cb] += 1
                    need -= 1
            assert need == 0, (cat, diff)
        # validate per-shard combo sums
        for i in range(len(sizes)):
            assert sum(combos_per_shard[i].values()) == sizes[i], (cat, i, combos_per_shard[i])
        for i in range(len(sizes)):
            shard = {
                "id": f"E{sid:02d}", "category": cat, "count": sizes[i],
                "combos": {cb: combos_per_shard[i][cb] for cb in COMBOS if combos_per_shard[i][cb] > 0},
                "features": {},
            }
            shards.append(shard); sid += 1

    # 全局跨所有分片分配特征配额（按 combo 的数量加权；不是每个板块各分一份）
    for cb in COMBOS:
        weights = [s["combos"].get(cb, 0) for s in shards]
        if sum(weights) == 0:
            continue
        for f, amt in FEAT_BY_COMBO.get(cb, {}).items():
            alloc = apportion(amt, weights)
            for s, a in zip(shards, alloc):
                if a:
                    s["features"][f] = s["features"].get(f, 0) + a
    for s in shards:
        assert sum(s["features"].values()) <= s["count"], (s["id"], s["features"], s["count"])
    import json, os
    HERE = os.path.dirname(os.path.abspath(__file__))
    OUT = os.path.join(HERE, "_expand3000", "manifest.json")
    json.dump({"total": sum(s["count"] for s in shards), "shard_count": len(shards), "shards": shards,
               "feature_targets": FEAT_TARGET, "feature_by_combo": FEAT_BY_COMBO},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("total", sum(s["count"] for s in shards), "shards", len(shards))
    from collections import Counter
    sc = Counter(); ec = Counter()
    for s in shards:
        for cb, n in s["combos"].items():
            se, em = CMAP[cb]; sc[se] += n; ec[em] += n
    print("sentiment:", dict(sc)); print("emergency:", dict(ec))
    print("feature totals:", {f: sum(s["features"].get(f, 0) for s in shards) for f in FEAT_TARGET})
    for s in shards[:3]: print(json.dumps(s, ensure_ascii=False))
    print("last:", json.dumps(shards[-1], ensure_ascii=False))

if __name__ == "__main__":
    main()

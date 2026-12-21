# -*- coding: utf-8 -*-
"""独立测试集 800 条的管理清单（12 板块 × 1 片，不与训练混合）。"""
COMBOS = ["NN", "NA", "NU", "ZN", "ZA", "ZU", "PN", "PA"]
CMAP = {"NN": ("negative", "normal"), "NA": ("negative", "attention"), "NU": ("negative", "urgent"),
        "ZN": ("neutral", "normal"), "ZA": ("neutral", "attention"), "ZU": ("neutral", "urgent"),
        "PN": ("positive", "normal"), "PA": ("positive", "attention")}
# 12 板块 (NN, NA, NU, ZN, ZA, ZU, PN, PA)
T_M = {
    "学业": [25, 28, 2, 20, 3, 1, 10, 1],
    "恋爱": [18, 24, 6, 10, 3, 1, 7, 1],
    "求职": [20, 15, 0, 18, 3, 0, 14, 0],
    "游戏": [15, 12, 0, 12, 0, 0, 11, 0],
    "家庭": [12, 12, 5, 14, 4, 1, 11, 1],
    "心理": [8, 28, 15, 10, 6, 3, 17, 3],
    "求助": [8, 20, 10, 10, 8, 3, 9, 2],
    "找搭子": [5, 2, 0, 20, 0, 0, 23, 0],
    "失物招领": [6, 2, 0, 18, 0, 0, 14, 0],
    "市场": [8, 0, 0, 20, 0, 0, 12, 0],
    "闲聊": [15, 10, 0, 25, 2, 0, 18, 0],
    "生活": [30, 17, 2, 28, 6, 1, 14, 2],
}
# 测试集特征切片（给错误分析用，可重叠）
FEAT_BY_COMBO = {
    "PN": {"recovery": 70, "positive_feedback": 60, "slang": 15, "mixed": 15},
    "PA": {"mixed": 10},
    "NA": {"sarcasm": 50, "slang": 25, "hyperbole": 20, "mixed": 20, "implicit_risk": 20},
    "NN": {"sarcasm": 10, "slang": 10, "hyperbole": 60},
    "NU": {"implicit_risk": 35, "slang": 5},
    "ZA": {"mixed": 20, "slang": 10, "implicit_risk": 5},
    "ZN": {"slang": 20, "mixed": 30},
    "ZU": {"implicit_risk": 10},
}

def apportion(total, weights):
    if total <= 0: return [0]*len(weights)
    s=sum(weights)
    raw=[total*w/s for w in weights]; fl=[int(x) for x in raw]; rem=total-sum(fl)
    for i in sorted(range(len(weights)), key=lambda i: raw[i]-fl[i], reverse=True)[:rem]: fl[i]+=1
    return fl

def main():
    cats=list(T_M)
    totals=[sum(T_M[c]) for c in cats]
    colsum=[sum(T_M[c][j] for c in cats) for j in range(8)]
    print("cat totals:",dict(zip(cats,totals)), "sum",sum(totals))
    print("cols:",colsum)
    assert colsum==[170,170,40,205,35,10,160,10], colsum
    assert sum(totals)==800
    for cb in COMBOS:
        j=COMBOS.index(cb)
        assert sum(FEAT_BY_COMBO.get(cb,{}).values())<=colsum[j], cb
    shards=[]; sid=1
    for c in cats:
        s={"id":f"T{sid:02d}","category":c,"count":totals[sid-1],
           "combos":{cb:T_M[c][j] for j,cb in enumerate(COMBOS) if T_M[c][j]>0},"features":{}}
        shards.append(s); sid+=1
    for cb in COMBOS:
        j=COMBOS.index(cb); w=[T_M[c][j] for c in cats]
        for f,amt in FEAT_BY_COMBO.get(cb,{}).items():
            alloc=apportion(amt,w)
            for s,a in zip(shards,alloc):
                if a: s["features"][f]=s["features"].get(f,0)+a
    for s in shards:
        assert sum(s["features"].values())<=s["count"], (s["id"], s["features"], s["count"])
    import json,os
    out=os.path.join(os.path.dirname(os.path.abspath(__file__)),"_tests","manifest.json")
    json.dump({"total":800,"shard_count":12,"shards":shards}, open(out,"w",encoding="utf-8"), ensure_ascii=False, indent=1)
    print("shards",len(shards),"feature totals",{f:sum(s["features"].get(f,0) for s in shards) for f in ["recovery","sarcasm","slang","hyperbole","mixed","implicit_risk","positive_feedback"]})
    for s in shards[:3]: print(json.dumps(s,ensure_ascii=False))

if __name__=="__main__":
    main()

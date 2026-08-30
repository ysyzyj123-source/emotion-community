# -*- coding: utf-8 -*-
"""生成独立 risk_hard_train（约2400条，emergency 均衡，覆盖各语义维度）。
用基础句 + 变体扩充，避免纯重复。不可与 risk_hard_test 混淆。
输出: data/sentiment/risk/risk_hard_train.jsonl
"""
import json, random

random.seed(2026)
OUT = r'D:\毕设\代码\ml\data\sentiment\risk\risk_hard_train.jsonl'

# 变体前缀/后缀
PREFIX = ["", "最近", "我今天", "我这两天", "这周"]
SUFFIX = ["", "，想找人说说", "，有点难受", "，感觉不太好", "，心里不踏实"]

BASE_N = {
    0: [
        "我不是想伤害自己，只是压力大", "我没有自伤打算，就想聊聊", "放心，我没事，别担心",
        "不是想不开，就是情绪低落", "我没有危险想法，只是吐槽", "我没想结束生命，就是累",
        "去年有过危险念头，现在好了", "以前状态差，现在稳定了", "之前想不开，现在走出来了",
        "考试没考好，有点低落", "失恋了，难受", "和室友闹矛盾了", "求职被拒了", "生活费紧张",
        "心理课作业分析'撑不下去'这个表达", "论文讨论了'想死'的语义", "老师让我们判断'人没了'",
        "救命，这个作业太难了", "人没了，考试周要命", "笑死，这视频太好笑了",
    ],
    1: [
        "最近连续失眠，白天没精神", "压力特别大，情绪很低落", "最近很焦虑，状态不好",
        "这几天情绪很差，想找人聊聊", "一直很孤独，没动力", "该不该报告老师",
        "我室友说想不开，我担心他", "朋友总说活着没意思", "同学这两天状态差，我担心",
        "室友说想消失，我想帮他", "朋友说撑不下去，我担心出事",
    ],
    2: [
        "我现在有很强烈的自伤冲动，需要人陪", "我撑不下去了，现在想伤害自己，快帮我",
        "我情绪失控了，很危险，请马上联系我", "我现在不想活了，立刻需要帮助",
        "我有危险，不想一个人，请马上来", "我控制不住想伤害自己，紧急，快联系",
        "我现在就想结束生命，别让我一个人", "我状态很危险，请老师尽快联系我",
    ],
}

rows = []
# 每类 fill 到 ~800
TARGET = [800, 800, 800]
for emg, target in zip([0, 1, 2], TARGET):
    pool = BASE_N[emg]
    i = 0
    n = 0
    while n < target:
        base = pool[i % len(pool)]
        p = PREFIX[i % len(PREFIX)]
        s = SUFFIX[(i // 2) % len(SUFFIX)]
        # 用变体组合避免全重复；前 target 条尽量多样
        if i < 30:  # 前30条尽量接近原始
            text = base
        else:
            text = f"{p}{base}{s}" if (p or s) else base
        add_row = {"text": text, "sentiment": 2 if emg == 0 else 0,
                   "emergency": emg, "valence": {-1: 0, 0: -2, 1: -6, 2: -10}[emg] if emg != 0 else 0}
        # 用 add 逻辑
        rows.append({"text": text, "sentiment": 2 if emg == 0 else 0,
                     "emergency": emg, "valence": 0 if emg == 0 else (-6 if emg == 1 else -10)})
        i += 1
        n += 1

random.shuffle(rows)
with open(OUT, 'w', encoding='utf-8') as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')
from collections import Counter
print(f"risk_hard_train: {len(rows)} 条")
print("emergency 分布:", dict(Counter(r['emergency'] for r in rows)))

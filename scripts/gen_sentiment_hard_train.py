# -*- coding: utf-8 -*-
"""生成 sentitude hard_train（提升复杂语义/难例：反讽/否定/转折/混合情绪/网络语/转述/过去-现在/客观/引用）。
约 4000 条，三类均衡。用于 Stage3 微调（不用于测试）。
输出: data/sentiment/synthetic/hard_train.jsonl
"""
import json, random

random.seed(2026)
OUT = r'D:\毕设\代码\ml\data\sentiment\synthetic\hard_train.jsonl'

rows = []

def add(text, sentiment, valence, emergency=0):
    rows.append({"text": text, "sentiment": sentiment, "emergency": emergency, "valence": valence})

# ----- 反讽(sarcasm) -> 负向 -----
for t in ["太好了，今天所有事情都搞砸了", "真棒，考试又挂科了", "呵呵，就这？",
          "太厉害了，又被坑了", "真好，努力全白费了", "厉害了我的哥，又搞砸了",
          "可以啊，又排队排好久", "真谢谢你，关键时刻掉链子", "棒极了，事情弄得更糟了",
          "恭喜我自己，又白忙一场"]:
    add(t, 0, -5)

# ----- 否定(negation) -> 中性/正向 -----
for t in ["我不是因为考试难过，只是今天有点累", "我没有生气，就是有点无语",
          "不是讨厌你，是我心烦", "我没有不开心，就是想静静", "别误会，我没事",
          "我没针对你，只是就事论事", "不是嫌你烦，是我忙", "我没有难过，别担心"]:
    add(t, 2, 0)

# ----- 转折/对比(contrast) -> 中性/正向 -----
for t in ["虽然课很难，但我坚持下来了", "虽然有点累，但完成很开心", "虽然失败，但收获很多",
          "开始很难，后来慢慢好了", "虽然忙，但很充实", "虽然考试没过，但努力了"]:
    add(t, 1, 4)

# ----- 混合情绪 -> 中性/正向 -----
for t in ["既开心又有点舍不得", "拿到offer高兴，但离开朋友难过", "又激动又紧张",
          "开心但也担心", "虽然累但是开心", "又想哭又想笑"]:
    add(t, 1, 3)

# ----- 网络语/口语 -----
for t in ["救命，这视频太好笑了", "笑死，这作业也太难了", "人麻了，今天太多课了",
          "我真的会谢，又加班了", "绷不住了，这剧太好哭了", "太绝了，这个段子",
          "绝了，这个梗", "笑不活了，这综艺"]:
    add(t, 1 if "好笑" in t or "笑" in t else 1, 4)

# ----- 转述(reported) -> 中性/负向 -----
for t in ["朋友说他最近压力很大，我有点担心", "同学说他状态不好", "室友说想家了",
          "朋友说他考试没考好，很难过", "同学说他找工作不顺利"]:
    add(t, 1 if "状态好" not in t else 1, 1)

# ----- 过去vs现在 -> 正向/中性 -----
for t in ["以前很迷茫，现在想清楚了", "之前很焦虑，现在好多了", "以前没动力，现在很积极",
          "去年很难，今年好多了", "过去很颓废，现在很努力"]:
    add(t, 1, 4)

# ----- 客观陈述 -> 中性 -----
for t in ["今天上了四节课", "下午有讲座", "明天要交作业", "图书馆人很多",
          "食堂开了新窗口", "这周末有活动"]:
    add(t, 2, 0)

# ----- 引用/学术 -> 中性 -----
for t in ["老师说这个公式很重要", "文献里提到的方法很常见", "作业要求分析这段文字",
          "论文里讨论了这个问题", "课堂上讲到这个话题"]:
    add(t, 2, 0)

# 填充到三类均衡 ~1300 条
sent_counts = {}
for r in rows:
    sent_counts[r['sentiment']] = sent_counts.get(r['sentiment'], 0) + 1

def fill(rows_pool, target):
    out = []
    for i in range(target):
        out.append(dict(rows_pool[i % len(rows_pool)]))
    return out

# 分别按 sentiment 填充到 ~1300
by_sent = {0: [], 1: [], 2: []}
for r in rows:
    by_sent[r['sentiment']].append(r)
final = []
for s in [0, 1, 2]:
    pool = by_sent[s]
    if pool:
        final.extend(fill(pool, 1300))
random.shuffle(final)
with open(OUT, 'w', encoding='utf-8') as f:
    for r in final:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')
from collections import Counter
print(f"sentiment hard_train: {len(final)} 条")
print("sentiment 分布:", dict(Counter(r['sentiment'] for r in final)))

# -*- coding: utf-8 -*-
"""补充善意劝阻/关心语料到回复训练集(标友善)，让模型分清"别知道/对你不好"是关心而非攻击。"""
import json, random
from collections import Counter

random.seed(11)
TRAIN = r'D:\毕设\代码\ml\data\reply\reply_train.jsonl'
VAL = r'D:\毕设\代码\ml\data\reply\reply_val.jsonl'
train = [json.loads(l) for l in open(TRAIN, encoding='utf-8') if l.strip()]
val = [json.loads(l) for l in open(VAL, encoding='utf-8') if l.strip()]

# 善意劝阻/关心表达(攻击值低, 阳光值高, 友善)
CARE = [
    "知道这件事对你不好，还是别打听了", "你还是别知道了，为你好", "别知道了，对你没好处",
    "这件事你还是不知道为好", "别打听这些，对你不好", "知道得太多对你没好处",
    "为你好，这事别深究", "听我一句，别管这事", "别想太多，好好休息",
    "这事你还是别掺和的好", "知道多了心情会不好，别问了", "别追着问了，对你有好处",
    "有些事不知道更好，别为难自己", "别再打听了，伤身体", "我劝你别知道，对你有好处",
    "别问那么细，对你不好", "理解你的好奇心，但这事知道对你没好处",
    "为你好所以告诉你别知道", "这件事心里有数就行，别声张",
    "你没必要知道这些，对你好意提醒", "少打听，多休息", "这就是为你好才劝你别问",
]

def add(rows, pool, ag_min, ag_max, sun_min, sun_max, copies):
    n = 0
    for text in pool:
        for _ in range(copies):
            rows.append({'text': text,
                         'aggression': round(random.uniform(ag_min, ag_max), 3),
                         'sunshine': round(random.uniform(sun_min, sun_max), 3),
                         'label': '友善'})
            n += 1
    return n

added = add(train, CARE, 0.0, 0.15, 0.75, 1.0, 40)
add(val, CARE[:20], 0.0, 0.15, 0.75, 1.0, 15)

random.shuffle(train)
with open(TRAIN, 'w', encoding='utf-8') as f:
    for r in train:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')
with open(VAL, 'w', encoding='utf-8') as f:
    for r in val:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')

print(f"新增善意劝阻语料 {added} 条")
print(f"训练集 {len(train)} 条, 标签分布: {dict(Counter(r['label'] for r in train))}")

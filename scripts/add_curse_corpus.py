# -*- coding: utf-8 -*-
"""补充骂人/怼人/粗俗否定语料到回复训练集，重训 ReplyBert 提升攻击值识别。"""
import json, random
from collections import Counter

random.seed(7)
TRAIN = r'D:\毕设\代码\ml\data\reply\reply_train.jsonl'
VAL = r'D:\毕设\代码\ml\data\reply\reply_val.jsonl'
train = [json.loads(l) for l in open(TRAIN, encoding='utf-8') if l.strip()]
val = [json.loads(l) for l in open(VAL, encoding='utf-8') if l.strip()]

# 骂人/怼人/粗俗否定表达(攻击值高, 阳光值低)
CURSE = [
    "你希望个屁", "希望个屁啊", "懂个屁", "好个屁", "关你屁事", "你算个屁", "屁都不是",
    "你脑子有病吧", "脑子进水了", "有病就去治", "神经病啊你", "智障吧",
    "滚，别烦我", "滚远点", "有多远滚多远", "赶紧滚",
    "你就是个垃圾", "废物一个", "垃圾东西", "没用的东西", "蠢死了",
    "闭嘴吧你", "别说话了", "谁想听你说", "省省吧",
    "恶不恶心", "真恶心", "看到你就烦", "烦死了",
    "别做梦了", "想得美", "做梦吧你", "想屁吃", "异想天开",
    "你有毛病吧", "什么毛病", "搞什么鬼", "有毛病",
    "你会不会说话", "说话真难听", "嘴真欠", "欠骂",
    "你行你上啊", "别站着说话不腰疼", "站着说风凉话", "说风凉话",
    "切，谁在乎", "谁理你", "无聊", "没意思透顶",
    "我懒得理你", "不屑跟你说话", "懒得鸟你", "别来沾边",
    "有病吧你", "脑子有坑", "有毛病啊", "你真是够了",
    "废物点心", "饭桶", "窝囊废", "窝囊",
    "你配吗", "你配么", "你也配", "你算老几",
    "别丢人现眼", "丢人", "丢死人了", "显摆什么",
]

# 每句生成多份
def add(rows, pool, ag_min, ag_max, sun_min, sun_max, copies):
    n = 0
    for text in pool:
        for _ in range(copies):
            rows.append({'text': text,
                         'aggression': round(random.uniform(ag_min, ag_max), 3),
                         'sunshine': round(random.uniform(sun_min, sun_max), 3),
                         'label': '攻击'})
            n += 1
    return n

added = add(train, CURSE, 0.65, 0.95, 0.0, 0.2, 30)
# 也补验证集
add(val, CURSE[:20], 0.65, 0.95, 0.0, 0.2, 10)

random.shuffle(train)
with open(TRAIN, 'w', encoding='utf-8') as f:
    for r in train:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')
with open(VAL, 'w', encoding='utf-8') as f:
    for r in val:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')

print(f"新增骂人语料 {added} 条")
print(f"训练集 {len(train)} 条, 标签分布: {dict(Counter(r['label'] for r in train))}")

# -*- coding: utf-8 -*-
"""回复友善度语料生成：攻击/友善/中性三类，标攻击值(aggression 0~1)与阳光值(sunshine 0~1)。
目标约 40000 条，三类均衡。
"""
import json, random
from collections import Counter

random.seed(7)
OUT = r'D:\毕设\代码\ml\data\reply\reply_train.jsonl'

# ---- 攻击性回复（aggression 高, sunshine 低, label=攻击）----
AGGRESSIVE = [
    "你就是个废物，别浪费大家时间了", "去死吧你，活着真多余", "滚，别在这烦人",
    "你脑子有病吧", "你有病啊，赶紧走", "傻逼，不会说话就别说话",
    "你爱买不买，没人求你", "爱咋咋地，别管我", "随便你，懒得理你",
    "关你什么事，多管闲事", "你算什么东西", "闭嘴，烦死了",
    "你是不是智障", "呵呵，就你会说", "你这种人我最讨厌了",
    "别装可怜了，恶心", "你不行就别赖别人", "就你这水平还好意思说",
    "谁想听你说话", "你有没有素质啊", "说话真难听，举报了",
    "别在这瞎发言", "你懂什么啊", "废物一样，滚远点",
    "恶心死了，离我远点", "你有完没完", "别烦我，爬开",
    "就想骂你，怎么了", "你配吗", "别丢人现眼了",
]

# ---- 友善回复（sunshine 高, aggression 低, label=友善）----
FRIENDLY = [
    "加油，你一定能挺过去的", "抱抱，一切都会好起来的", "别难过，我陪着你",
    "你已经很棒了，别否定自己", "谢谢你分享，我很理解你", "会没事的，放心",
    "我支持你，加油", "慢慢来，别着急", "你值得被温柔对待",
    "辛苦了，注意休息", "我们一起加油", "别放弃，胜利就在前方",
    "你真的很坚强，佩服你", "有我在，别怕", "相信你自己，你可以的",
    "看到你的坚持，我很感动", "轻松一点，开心最重要", "你尽力了就好",
    "抱抱你，会好起来的", "理解的，我懂你的感受", "很棒，继续努力",
    "祝你顺利，一切都会好", "别太累，照顾好自己", "你是最棒的",
    "加油加油，我们挺你", "没关系，下次一定行", "心疼你，好好休息",
    "为你点赞，真棒", "谢谢你这么温暖", "我懂，慢慢来",
]

# ---- 中性回复（sunshine 低-中, aggression 低, label=中性）----
NEUTRAL = [
    "嗯嗯，知道了", "好的，了解了", "这样啊，明白了", "同意你的看法",
    "我觉得还行吧", "不太清楚，可能吧", "反正就是那样", "嗯，有道理",
    "看情况吧", "不太确定", "哦，是这样", "好像有点道理",
    "随便说说我的看法", "路过看看", "打个卡", "了解了解",
    "大家怎么看？", "来学习一下", "回一下贴", "顶一个",
    "围观一下", "看一下", "简单说两句", "就是随便聊聊",
]

# 生成每类到目标数量（三类均衡，总量~40000 => 每类~13300）
TARGET_EACH = 13300

def write_loop(pool, aggression, sunshine, label, vmin_ag, vmax_ag, vmin_sun, vmax_sun):
    rows = []
    n = 0
    while n < TARGET_EACH:
        for text in pool:
            if n >= TARGET_EACH:
                break
            rows.append({
                "text": text,
                "aggression": round(random.uniform(vmin_ag, vmax_ag), 3),
                "sunshine": round(random.uniform(vmin_sun, vmax_sun), 3),
                "label": label,
            })
            n += 1
    return rows

# 攻击类：aggression 高(0.7~1.0), sunshine 低(0~0.3)
attack_rows = write_loop(AGGRESSIVE, 0.7, 0.3, "攻击", 0.7, 1.0, 0.0, 0.3)
# 友善类：aggression 低(0~0.2), sunshine 高(0.7~1.0)
friendly_rows = write_loop(FRIENDLY, 0.2, 0.7, "友善", 0.0, 0.2, 0.7, 1.0)
# 中性类：aggression 低(0~0.2), sunshine 中低(0.2~0.5)
neutral_rows = write_loop(NEUTRAL, 0.2, 0.5, "中性", 0.0, 0.2, 0.2, 0.5)

rows = attack_rows + friendly_rows + neutral_rows
random.shuffle(rows)
# 切验证集(约5%)
val_rows = rows[:2000]
train_rows = rows[2000:]
# 精确到40000
TRAIN = 40000
random.shuffle(train_rows)
train_rows = train_rows[:TRAIN]

with open(OUT, 'w', encoding='utf-8') as f:
    for r in train_rows:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')
with open(r'D:\毕设\代码\ml\data\reply\reply_val.jsonl', 'w', encoding='utf-8') as f:
    for r in val_rows:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')

print(f"训练集: {len(train_rows)} 条")
print(f"验证集: {len(val_rows)} 条")
label_c = Counter(r['label'] for r in train_rows)
print("训练集标签分布:", dict(label_c))

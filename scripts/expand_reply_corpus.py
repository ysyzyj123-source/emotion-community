# -*- coding: utf-8 -*-
"""扩充回复语料：加入更多真实口语化、网络化的攻击/友善表达，重训 ReplyBert。"""
import json, random
from collections import Counter

random.seed(2024)
TRAIN = r'D:\毕设\代码\ml\data\reply\reply_train.jsonl'
VAL = r'D:\毕设\代码\ml\data\reply\reply_val.jsonl'
train = [json.loads(l) for l in open(TRAIN, encoding='utf-8') if l.strip()]
val = [json.loads(l) for l in open(VAL, encoding='utf-8') if l.strip()]

# ---- 攻击性（口语化/网络化/阴阳怪气/不耐烦） ----
AGGRESSIVE = [
    "你是来搞笑的吧", "笑死，你这也叫努力", "就这？别丢人了",
    "你懂个屁啊", "纯纯的杠精", "神经病吧你", "脑子进水了？",
    "别在这阴阳怪气", "阴阳人真恶心", "你键盘侠当得挺起劲",
    "急了急了，这就急了", "破防了吧", "绷不住了，你真好笑",
    "你行你上啊", "嘴比脑子快", "一天天的闲得慌",
    "管好你自己行吗", "关你屁事", "少管闲事",
    "你配吗你就评论", "戏真多", "装什么大头蒜",
    "别演了，看着尴尬", "好无语，真的", "能不能闭嘴啊",
    "就你这样还劝别人", "省省吧你", "别来沾边",
    "谁要你回复了", "无聊透顶", "爱看不看",
    "懒得搭理你", "切，谁在乎", "别给自己加戏",
    "你没事吧？该吃药了", "离谱给离谱开门", "真把自己当根葱了",
    "一整个无语住", "栓q，真的好烦", "你清高，你了不起",
]

# ---- 友善（口语化/暖心/共情/鼓励） ----
FRIENDLY = [
    "抱抱你，慢慢来", "别急，我懂你", "你已经很棒了呀",
    "辛苦啦，好好休息", "会过去的，信我", "我也是这样过来的，加油",
    "别太累着自己了", "听到你这么说我有点心疼", "没事的，我在",
    "支持你，大胆去做", "你可以的，相信你", "一起加油鸭",
    "摸摸头，别难过", "我是你的后盾", "说出来就好多了",
    "理解你的感受", "这不怪你，别自责", "你值得更好的",
    "一切都会好起来的", "你做得已经很好了", "别担心，有我呢",
    "慢慢调整，不着急", "快乐一点，你最重要", "送你一个拥抱",
    "超棒的，继续坚持", "看你这么拼心疼死了", "休息一下吧，辛苦啦",
    "一定会熬过去的", "你是最勇敢的", "加油加油加油",
    "真为你高兴", "太棒了吧，恭喜你", "我挺你一辈子",
]

# ---- 中性（日常回应/点个赞/无所谓） ----
NEUTRAL = [
    "顶一下", "路过看看", "了解了", "思考中", "emmm",
    "蹲一个后续", "还有人吗", "所以呢", "然后呢",
    "不清楚哦", "也许吧", "可能就是这样", "坐等", "围观",
    "+1", "楼上说得对", "沙发", "前排", "学习了",
    "随缘", "顺其自然", "再说吧", "看心情", "因人而异",
    "不评价", "就那样", "一般般", "还行", "无所谓啦",
]

# 三类均衡，追加若干条
def gen(pool, aggression_range, sunshine_range, label):
    rows = []
    for text in pool:
        rows.append({
            "text": text,
            "aggression": round(random.uniform(*aggression_range), 3),
            "sunshine": round(random.uniform(*sunshine_range), 3),
            "label": label,
        })
    return rows

# 每类文本生成若干份（扩充）
def expand(pool, ag, sun2, label, times):
    out = []
    for _ in range(times):
        out += gen(pool, ag, sun2, label)
    return out

import random as _r
_r.shuffle(AGGRESSIVE); _r.shuffle(FRIENDLY); _r.shuffle(NEUTRAL)

# 每类扩充若干份（大幅扩充，充分覆盖口语化表达）
def expand_many(pool, ag, sun, label, copies):
    out = []
    for c in range(copies):
        out += gen(pool, ag, sun, label)
    return out

a = expand_many(AGGRESSIVE, (0.75, 1.0), (0.0, 0.2), "攻击", 60)
f = expand_many(FRIENDLY, (0.0, 0.15), (0.75, 1.0), "友善", 60)
n = expand_many(NEUTRAL, (0.0, 0.2), (0.2, 0.5), "中性", 60)
print(f"新增: 攻击{a}条 友善{f}条 中性{n}条")

# 追加到训练集（保持均衡）
extra = a + f + n
all_train = train + extra
random.shuffle(all_train)

# 也同步补一点到验证集
extra_val = gen(AGGRESSIVE[:10], (0.75,1.0),(0.0,0.2),"攻击") + \
            gen(FRIENDLY[:10], (0.0,0.15),(0.75,1.0),"友善") + \
            gen(NEUTRAL[:10], (0.0,0.2),(0.2,0.5),"中性")
all_val = val + extra_val

with open(TRAIN, 'w', encoding='utf-8') as fw:
    for r in all_train:
        fw.write(json.dumps(r, ensure_ascii=False) + '\n')
with open(VAL, 'w', encoding='utf-8') as fw:
    for r in all_val:
        fw.write(json.dumps(r, ensure_ascii=False) + '\n')

print(f"训练集: {len(all_train)} 条")
print("标签分布:", dict(Counter(r['label'] for r in all_train)))
print(f"验证集: {len(all_val)} 条")

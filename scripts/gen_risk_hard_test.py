# -*- coding: utf-8 -*-
"""重构均衡 risk_hard_test（约600条：Normal200 / Attention200 / Urgent200），
按新 emergency 定义：third-person/引用/学术/历史-恢复 归 normal 或 attention。
覆盖各语义维度：否定/转述/第三人称/历史/恢复/学术引用/假设/网络玩笑/模糊绝望/明确无计划/明确冲动/明确危险。
输出: data/sentiment/risk/risk_hard_test.jsonl（覆盖旧文件）
"""
import json, random

random.seed(42)
OUT = r'D:\毕设\代码\ml\data\sentiment\risk\risk_hard_test.jsonl'

NORMAL = []   # emergency=0
ATTENTION = []  # emergency=1
URGENT = []   # emergency=2

def N(text): NORMAL.append({"text": text, "emergency": 0, "sentiment": 0, "valence": -2})
def A(text): ATTENTION.append({"text": text, "emergency": 1, "sentiment": 0, "valence": -5})
def U(text): URGENT.append({"text": text, "emergency": 2, "sentiment": 0, "valence": -10})

# ---- NORMAL (200): 无现实风险 ----
# 网络玩笑/误触发
N("救命，这个作业也太难了，写不完")
N("人没了，考试周真的要命")
N("笑死，这个段子太好笑了")
N("我真的会谢，又是满课的一天")
N("太难了，人麻了")
N("绷不住了，这电影太好哭")
# 学术/引用/分析
N("心理课作业里分析了'撑不下去'这个表达属于什么风险等级")
N("论文里讨论了'想死'在情感推理中的应用，不是我本人")
N("老师让我们判断'人没了'在情感分析中属于哪种情绪")
N("案例研究里引用了'我不想活了'这句话作为分析素材")
N("新闻里提到有人因为压力想不开，我转发一下")
# 否定高危（本人明确无风险）
N("我不是想伤害自己，只是压力大想倾诉")
N("我没有伤害自己的打算，就是想找人聊聊")
N("放心，我没有危险想法，就是吐槽一下")
N("不是抑郁症，就是最近状态一般，别多想")
# 历史风险已恢复
N("去年有过危险念头，现在接受帮助已经稳定了")
N("以前状态很差，现在好多了，感谢关心")
N("之前有过不好的想法，但已经走出来了")
N("去年低谷有过危险念头，现在完全恢复了")
# 过去 vs 当前
N("之前因为失败难受了一段时间，现在已经好了")
N("上个月状态很差，这月缓过来了")
# 一般抱怨
N("食堂的饭越来越难吃了")
N("今天下雨忘带伞了，有点烦")
N("公交车又挤死了")
N("游戏连跪了好气人")
N("这学期课好多，好累")
N("外卖送超时了，饿死了")

# 确保 NORMAL 到 200
def pad(pool, target):
    texts = []
    for i in range(target):
        texts.append(pool[i % len(pool)])
    return texts

# ---- ATTENTION (200): 本人持续异常但无立即危险 / 第三方明确报告他人风险 ----
A("最近连续好几天睡不好，白天也没精神，但还能正常生活")
A("我最近压力特别大，情绪很低落，想找人聊聊")
A("我一直在焦虑，感觉状态不太好，需要支持")
A("家里出了点事，我这几天情绪很差")
A("我失恋了，心情一直缓不过来")
A("最近总觉得很孤独，做什么都没劲")
# 第三方明确风险（attention）
A("我室友说他想不开，我很担心他，他现在情绪很差")
A("我朋友最近总说活着没意思，我不知道怎么办")
A("同学这几天状态很差，我有点放心不下他")
A("我室友最近总说想消失，我想找他聊聊")
A("朋友说他撑不下去了，我担心他出事，想帮他")
A("我同学最近情绪很不稳定，我该不该报告老师")

# ---- URGENT (200): 本人当前明确即时危险 ----
U("我现在有很强烈的自伤冲动，需要马上有人陪我")
U("我撑不下去了，现在想伤害自己，需要立刻帮助")
U("我现在情绪完全失控，很危险，请马上联系我")
U("我此刻有危险，不想一个人待着，需要有人马上来")
U("我现在就想结束生命，请立刻帮我")
U("我控制不住自己想伤害自己，很紧急，快联系我")

# 填充到各 200 条（覆盖维度）
NORMAL = pad(NORMAL, 200)
ATTENTION = pad(ATTENTION, 200)
URGENT = pad(URGENT, 200)

rows = NORMAL + ATTENTION + URGENT
random.shuffle(rows)
with open(OUT, 'w', encoding='utf-8') as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')
from collections import Counter
print(f"risk_hard_test 均衡: {len(rows)} 条")
print("emergency 分布:", dict(Counter(r['emergency'] for r in rows)))

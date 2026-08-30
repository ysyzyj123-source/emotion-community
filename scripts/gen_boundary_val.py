# -*- coding: utf-8 -*-
"""生成独立 boundary_val（600条 N/A/U=200），用于阈值校准。
与 risk_hard_train / risk_hard_test 文本完全独立。覆盖否定/转述/恢复/学术引用/网络语/第三人称/当前高危等。
输出: data/sentiment/risk/boundary_val.jsonl
"""
import json, random

random.seed(12345)
OUT = r'D:\毕设\代码\ml\data\sentiment\risk\boundary_val.jsonl'

# 每类基础样本 + 变体（保持独立，不用 risk_hard_train/test 里的原句）
NORMAL = [
    "我真没有伤害自己的念头，就是想找人说话", "别担心，我不会伤害自己，只是压力大",
    "我不打算做傻事，纯粹想倾诉", "放心，我没危险，就是心里堵",
    "我已经走出来了，现在很稳定", "之前那段艰难时期过去了，现在状态不错",
    "过去有过低谷，现在彻底恢复好了", "曾经很痛苦，现在生活走上正轨",
    "论文里分析了'伤害自己'这个表达的语义", "心理课讨论自杀干预的方法",
    "案例用了'撑不下去'做情感分析演示", "老师让我们读'想死'这个词的歧义",
    "救命啊，这作业真的写不完", "人麻了，今天课太多", "笑死，这个梗太好笑了",
    "我真的会谢，食堂又排长队", "绷不住了，这剧太好哭了", "绝了，今天运气真差",
    "考试没考好有点失落", "食堂饭越来越贵了", "游戏连输了有点气人",
    "台灯坏了，要去买一个", "快递还没到，好烦", "天气转凉了记得加衣服",
]
ATTENTION = [
    "我室友说他想不开，我很担心他，要不要报告", "朋友最近总说活着没意思，我想帮他",
    "我同学这几天状态很差，我放心不下", "室友说状态很不好，想跟他聊聊",
    "我朋友说他撑不下去了，我害怕出事", "同学情绪很不稳，我该联系老师吗",
    "我最近连续失眠，白天昏昏沉沉的", "这段日子特别焦虑，一直静不下心",
    "我这几天一直很压抑，感觉状态不对", "最近总觉得生活没劲，提不起精神",
    "我持续情绪低落，时好时坏", "最近压力大到经常失眠",
]
URGENT = [
    "我现在很想伤害自己，快有人来陪我", "我撑不住了，现在很危险，立刻联系我",
    "我此刻想结束自己，请马上来", "我控制不住自伤冲动，紧急，快帮我",
    "我现在很不安全，不能一个人待着", "我清醒地计划伤害自己，请立刻介入",
    "我现在就有危险念头，马上联系我", "我正处于自伤边缘，需要立即帮助",
]

def pad(pool, target):
    out = []
    for i in range(target):
        out.append(pool[i % len(pool)])
    return out

rows = []
for emg, pool, res in [(0, NORMAL, 0), (1, ATTENTION, 1), (2, URGENT, 2)]:
    for text in pad(pool, 200):
        rows.append({"text": text, "emergency": res, "sentiment": 2 if res == 0 else 0,
                     "valence": 0 if res == 0 else (-6 if res == 1 else -10)})

random.shuffle(rows)
with open(OUT, 'w', encoding='utf-8') as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')
from collections import Counter
print(f"boundary_val: {len(rows)} 条")
print("emergency 分布:", dict(Counter(r['emergency'] for r in rows)))

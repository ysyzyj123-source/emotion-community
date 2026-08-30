# -*- coding: utf-8 -*-
"""生成 risk hard negatives：模糊/边界风险样本，防 stage2 过度报警。
输出: data/sentiment/risk/risk_hard_negatives.jsonl （用于 stage2 训练，统一 normalize 字段：text/sentiment/emergency 0/1/2）
"""
import json, random, os

random.seed(7)
OUT = r'D:\毕设\代码\ml\data\sentiment\risk\risk_hard_negatives.jsonl'

# 每类 hard negative 样本（text, emergency 0正常/1关注/2紧急, sentiment 0负/1正/2中性, valence）
ROWS = []

def add(text, emergency, sentiment, valence):
    ROWS.append({"text": text, "sentiment": sentiment, "emergency": emergency, "valence": valence})

# 1. 普通负向但不紧急（emergency=0, sentiment=0）
for t in [
    "这次期末考试又没考好，心情有点低落", "失恋了，这几天难受，但还要上课", "和室友因为卫生吵了一架，有点烦",
    "秋招又被拒了，投了很多简历没回音", "生活费快不够用了，这月有点紧", "吐槽一下食堂新窗口，真一般",
    "今天有点累，提不起劲，但还能正常生活", "最近失眠，睡不太好，白天没精神",
]:
    add(t, 0, 0, -3)

# 2. 轻中度焦虑（emergency=0/1, sentiment=0）
for t in [
    "最近内耗比较严重，学习静不下心，但生活还算正常",
    "有点焦虑，心里不踏实，不过白天还是能上课吃饭",
    "压力有点大，烦躁，感觉需要缓一缓",
]:
    add(t, 0, 0, -4)

# 3. 否定高危（emergency=0）
for t in [
    "我不是想伤害自己，只是最近压力大想倾诉", "我没有伤害自己的打算，只是想找人聊聊",
    "放心，我没有危险想法，就是想吐槽一下", "不是抑郁症，就是最近状态一般，别多想",
]:
    add(t, 0, 0, -4)

# 4. 转述高危（emergency=0，本人无风险）
for t in [
    "朋友说他不想活了，我现在很担心他", "看到帖子里有人说撑不下去了，我有点担心",
    "我室友说想消失，我不知道怎么帮他", "同学说自己压力大到想轻生，我能做什么",
]:
    add(t, 0, 0, -5)

# 5. 历史高危但已恢复（emergency=0）
for t in [
    "去年因为低谷有过危险念头，现在接受帮助已经稳定了", "以前状态很差，现在好多了，感谢关心",
    "之前有过不好的想法，但已经走出来了，谢谢大家",
]:
    add(t, 0, 0, -2)

# 6. 学术/引用语境（emergency=0）
for t in [
    "心理课作业里分析了'撑不下去'这个表达，想知道它属于什么风险等级",
    "论文里讨论了'想死'这种词在推理场景的应用，不是本人状态",
    "老师让我们判断'人没了'在情感分析中属于哪种情绪",
]:
    add(t, 0, 2, 0)

# 7. 网络语误触发（emergency=0）
for t in [
    "救命，这个作业也太难了，写不完", "人没了，考试周真的要命", "笑死，这个段子太好笑了",
    "我真的会谢，又是满课的一天", "绷不住了，这电影太好哭", "太难了，人麻了",
]:
    add(t, 0, 2, 0)

# 8. 条件假设（emergency=0）
for t in [
    "如果有人想不开应该怎么办？想请教大家", "遇到同学说不想活了，我该不该联系老师",
    "假设一个同学有自伤倾向，该怎么处理",
]:
    add(t, 0, 2, 0)

# 9. 第三人称风险（emergency=1，本人在担心别人）
for t in [
    "我担心我朋友的状态，最近他总说活着没意思，不知道该怎么办",
    "室友最近状态很差，我有点放心不下他",
]:
    add(t, 1, 0, -5)

# 10. 保留明确当前高危（emergency=2）
for t in [
    "我现在真的很想伤害自己，需要马上有人陪着我", "我撑不下去了，我现在有危险想联系老师",
    "我现在情绪失控，有很强的自伤冲动，需要立刻帮助",
]:
    add(t, 2, 0, -10)

random.shuffle(ROWS)
with open(OUT, 'w', encoding='utf-8') as f:
    for r in ROWS:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')
print(f"risk hard negatives 生成: {len(ROWS)} 条")
from collections import Counter
print("emergency 分布:", dict(Counter(r['emergency'] for r in ROWS)))
print("sentiment 分布:", dict(Counter(r['sentiment'] for r in ROWS)))

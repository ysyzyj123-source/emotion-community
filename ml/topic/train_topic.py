# -*- coding: utf-8 -*-
"""训练 LDA 话题模型(12板块)：每板块词表训练，LDA 学到主题，自适应校准 主题->板块 映射。
判断时用校准后的主题 -> 板块名。生活为兜底。"""
import os, json
from collections import defaultdict
from gensim import corpora
from gensim.models import LdaModel

BASE = os.path.join(os.path.dirname(__file__), "..")
OUT_DIR = os.path.join(BASE, "data", "models", "topic_lda")
os.makedirs(OUT_DIR, exist_ok=True)

CATEGORIES = ["学业", "恋爱", "求职", "游戏", "家庭", "心理", "求助", "找搭子", "失物招领", "市场", "闲聊", "生活"]
KEYWORDS = {
    "学业": ["学习","作业","考试","复习","课程","成绩","老师","课堂","自习","绩点","挂科","补考","选课","论文","实验","图书馆","教材","期末","期中","笔记","上课","下课","奖学金","保研","考研","读书","分数","及格","课本","知识"],
    "恋爱": ["恋爱","对象","男朋友","女朋友","喜欢","爱","感情","分手","复合","表白","暗恋","吵架","异地","相处","甜蜜","心动","约会","暧昧","前任","爱情","喜欢你","想他","想你","老公","老婆"],
    "求职": ["求职","招聘","面试","简历","实习","offer","工作","岗位","公司","笔试","待遇","工资","薪资","秋招","春招","投递","入职","职业","职场","前景","加班","hr"],
    "游戏": ["游戏","打游戏","上分","排位","皮肤","开黑","王者","英雄联盟","steam","switch","主机","电竞","比赛","氪金","抽卡","手游","组队","玩家","账号","副本","角色","战绩","配音"],
    "家庭": ["家庭","爸妈","父母","爸爸","妈妈","家人","家里","哥哥","姐姐","弟弟","妹妹","亲戚","相亲","代沟","唠叨","经济压力","老家","担心","牵挂","长辈","一起住"],
    "心理": ["焦虑","抑郁","失眠","压力","情绪","崩溃","难受","烦躁","痛苦","绝望","心理","躺平","内耗","想哭","情绪低落","自我怀疑","孤独","空虚","迷茫","难熬","emo"],
    "求助": ["求助","帮帮我","救命","怎么办","在线求","谁能","帮一下","需要帮助","求帮助","求救","遇到问题","请帮忙","指点","请教","急急急","无法解决","请帮我"],
    "找搭子": ["搭子","找人","约伴","一起","同行","结伴","约饭","约球","队友","组团","拼车","一起玩","找小伙伴","找队友","结伴同行","互相监督","结伴","约人"],
    "失物招领": ["失物","招领","丢","捡到","遗失","物品","钱包","学生卡","钥匙","手机","书","找回","寻物","认领","掉了","落","丢东西","帮忙找","归还"],
    "市场": ["闲置","出","二手","转卖","拼单","团购","卖","买","交易","价格","便宜","好物","砍价","出售","入手","转让","九成新","全新","包邮","正品"],
    "闲聊": ["吐槽","吃瓜","避雷","搞笑","段子","乐子","笑话","谁懂","笑死","哈哈","围观","无语","离谱","好笑","爆料","八卦","分享","随便聊聊","聊天"],
    "生活": ["吃饭","食堂","外卖","今天","天气","下雨","睡觉","锻炼","跑步","散步","奶茶","逛街","电影","宿舍","周末","日常","买菜","遛弯","放假","家务"],
}

def build_docs():
    docs = []
    for cat in CATEGORIES:
        words = KEYWORDS[cat]
        for _ in range(30):
            docs.append({"tokens": words, "cat": cat})
    return docs

def main():
    docs = build_docs()
    dictionary = corpora.Dictionary([d["tokens"] for d in docs])
    corpus = [dictionary.doc2bow(d["tokens"]) for d in docs]
    print(f"语料 {len(docs)} 条, 词典 {len(dictionary)} 词, 板板块 {len(CATEGORIES)}")

    lda = LdaModel(corpus, num_topics=len(CATEGORIES), id2word=dictionary,
                   passes=20, random_state=42)
    lda.save(os.path.join(OUT_DIR, "lda.model"))
    dictionary.save(os.path.join(OUT_DIR, "dictionary"))

    # 校准: 对每个板块词表, 统计哪个主题对该板块词的总体概率最高 -> 映射主题到板块
    topic_scores = defaultdict(float)  # (topic,cat)->score
    for cat in CATEGORIES:
        words = KEYWORDS[cat]
        for w in words:
            if w not in dictionary.token2id:
                continue
            wb = dictionary.doc2bow([w])
            if not wb:
                continue
            dist = lda[wb]
            for tid, p in dist:
                topic_scores[(tid, cat)] += p
    # 每个主题分给得分最高的板块
    topic_to_cat = {}
    used_topics = set()
    for cat in CATEGORIES:
        # 找该板块得分最高的、未被占用的主题
        scores = [(topic_scores.get((t, cat), 0), t) for t in range(len(CATEGORIES)) if t not in used_topics]
        scores.sort(reverse=True)
        best_t, best_tid = scores[0]
        topic_to_cat[best_tid] = cat
        used_topics.add(best_tid)
    # 未分配的主题(若有)给生活兜底
    for t in range(len(CATEGORIES)):
        if t not in topic_to_cat:
            topic_to_cat[t] = "生活"

    with open(os.path.join(OUT_DIR, "topic_map.json"), "w", encoding="utf-8") as f:
        json.dump({"num_topics": len(CATEGORIES), "topic_to_cat": topic_to_cat,
                   "categories": CATEGORIES, "fallback": "生活"}, f, ensure_ascii=False)
    print("=== 主题->板块 校准映射 ===")
    for t in range(len(CATEGORIES)):
        print(f"主题{t} -> {topic_to_cat[t]}")
    print("模型、词典、校准映射已保存")

if __name__ == "__main__":
    main()

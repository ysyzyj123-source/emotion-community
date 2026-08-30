"""话题分流推理服务（板块词表加权匹配，保留 LDA 接口 /predict）。

独立部署，监听 5052 端口。
接口: POST /predict body {"text": "..."}
返回: {"topic_label": 板块名, "category": 板块名, "prob": 最高命中率, "topic_dist": {}}

分流逻辑：文本 jieba 分词后，按各板块词表命中单词数加权，选命中率最高的板块；
无命中归兜底"生活"。
用法（在 ml 目录）：
    .venv\\Scripts\\python.exe topic\\server.py
"""
import os
import sys
import json

import jieba
from flask import Flask, request, jsonify

BASE = os.path.join(os.path.dirname(__file__), "..")
app = Flask(__name__)
fallback = "生活"

STOPWORDS = set(
    "的 了 是 在 和 我 你 他 她 它 也 都 就 很 要 会 能 不 有 好 想 这 那 怎么 什么 一个 今天 晚上 感觉 觉得 吗 啊 呀 吧 下 上 中 里 个 到 把 被 让 给 对 从 为 些 又 再 还 着 过 来 去 后 前 时候 现在 还是 这个".split()
)

# 各板块词表（词表加权匹配；词不依赖训练，直接可解释）
KEYWORDS = {
    "学业": ["学习","作业","考试","复习","课程","成绩","老师","课堂","自习","绩点","挂科","补考","选课","论文","实验","图书馆","教材","期末","笔记","上课","下课","奖学金","保研","考研","读书","分数","及格","课本"],
    "恋爱": ["恋爱","对象","男朋友","女朋友","喜欢","爱","感情","分手","复合","表白","暗恋","吵架","异地","相处","甜蜜","心动","约会","暧昧","前任","爱情","想你","心动"],
    "求职": ["求职","招聘","面试","简历","实习","offer","工作","岗位","公司","笔试","待遇","工资","薪资","秋招","春招","投递","入职","职业","职场","前景","加班","hr"],
    "游戏": ["游戏","打游戏","上分","排位","皮肤","开黑","王者","英雄联盟","steam","switch","主机","电竞","比赛","氪金","抽卡","手游","组队","玩家","账号","副本","角色","战绩"],
    "家庭": ["家庭","爸妈","父母","爸爸","妈妈","家人","家里","哥哥","姐姐","弟弟","妹妹","亲戚","相亲","代沟","唠叨","经济压力","老家","担心","牵挂","长辈"],
    "心理": ["焦虑","抑郁","失眠","压力","情绪","崩溃","难受","烦躁","痛苦","绝望","心理","躺平","内耗","想哭","情绪低落","自我怀疑","孤独","空虚","迷茫","难熬"],
    "求助": ["求助","帮帮我","救命","怎么办","在线求","谁能","帮一下","需要帮助","求帮助","求救","遇到问题","请帮忙","指点","请教","急急急","无法解决"],
    "找搭子": ["搭子","找人","约伴","一起","同行","结伴","约饭","约球","队友","组团","拼车","一起玩","找小伙伴","找队友","结伴同行","互相监督","结伴"],
    "失物招领": ["失物","招领","丢","捡到","遗失","物品","钱包","学生卡","钥匙","手机","书","找回","寻物","认领","掉了","落","丢东西","帮忙找","归还"],
    "市场": ["闲置","出","二手","转卖","拼单","团购","卖","买","交易","价格","便宜","好物","砍价","出售","入手","转让","九成新","全新","包邮","正品"],
    "闲聊": ["吐槽","吃瓜","避雷","搞笑","段子","乐子","笑话","谁懂","笑死","哈哈","围观","无语","离谱","好笑","爆料","八卦","分享","随便聊聊","聊天"],
    "生活": ["吃饭","食堂","外卖","天气","下雨","睡觉","锻炼","跑步","散步","奶茶","逛街","电影","宿舍","周末","日常","买菜","遛弯","放假","家务"],
}


def tokenize(text):
    return [w for w in jieba.lcut(text) if w.strip() and w not in STOPWORDS and len(w) > 1]


def classify(text):
    """按板块词表加权匹配，选命中率最高的板块；无命中归兜底生活。"""
    tokens = tokenize(text)
    best_cat = fallback
    best_score = 0
    scores = {}
    for cat, words in KEYWORDS.items():
        hits = sum(1 for w in tokens if w in words)
        # 也检查子串匹配(如"期末""挂科"在一个词里)
        if hits == 0:
            hits = sum(1 for w in words if w in text)
        scores[cat] = hits
        if hits > best_score:
            best_score = hits
            best_cat = cat
    total = sum(scores.values()) or 1
    prob = round(best_score / total, 4)
    return best_cat, prob, scores


@app.post("/predict")
def predict():
    data = request.get_json() or {}
    text = (data.get("text") or "").strip()
    if not text:
        return jsonify({"error": "text is empty"}), 400

    category, prob, scores = classify(text)
    return jsonify({
        "topic_label": category,
        "category": category,
        "prob": prob,
        "topic_dist": {str(k): v for k, v in scores.items()},
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5052, debug=False)

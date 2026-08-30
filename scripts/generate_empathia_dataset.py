"""Empathia V2.1 合成语料生成脚本（对话框：南向模板驱动，含风险集）。"""
import os
import re
import json
import random
import zipfile
from collections import defaultdict, Counter

import pandas as pd


# ============================================================
# 配置
# ============================================================

SEED = 20260831
random.seed(SEED)

OUTPUT_DIR = "empathia_generated"
MAIN_DIR = os.path.join(OUTPUT_DIR, "main_corpus")
RISK_DIR = os.path.join(OUTPUT_DIR, "risk_corpus")

os.makedirs(MAIN_DIR, exist_ok=True)
os.makedirs(RISK_DIR, exist_ok=True)


SENTIMENT_MAP = {
    0: "negative",
    1: "positive",
    2: "neutral"
}

EMERGENCY_MAP = {
    0: "normal",
    1: "attention",
    2: "urgent"
}


# ============================================================
# 1. 校园 Topic 场景词库
# ============================================================

SCENES = {

    "academic": [
        "期末考试",
        "高数作业",
        "专业课复习",
        "选课抢课",
        "绩点排名",
        "考研复习",
        "保研准备",
        "毕业论文",
        "毕业设计",
        "答辩准备",
        "实验报告",
        "课程小组作业",
        "学科竞赛",
        "奖学金评定",
        "补考",
        "早八课程",
        "四六级",
        "教师资格证考试",
        "考公复习",
        "课堂展示",
    ],

    "campus_life": [
        "一食堂",
        "二食堂",
        "图书馆占座",
        "校园网",
        "宿舍热水",
        "宿舍空调",
        "洗衣房",
        "快递站",
        "校车",
        "打印店",
        "教学楼自习室",
        "操场",
        "校园超市",
        "门禁",
        "停水停电",
        "寝室卫生",
        "校园活动",
        "澡堂",
        "充电桩",
        "食堂排队",
    ],

    "relationships": [
        "室友相处",
        "同班同学",
        "小组队友",
        "社团同学",
        "朋友关系",
        "舍友作息",
        "新生社交",
        "同专业同学",
        "学长学姐",
        "班级活动",
        "朋友误会",
        "室友卫生",
        "同学借东西",
        "社团分工",
        "聚餐",
        "被冷落",
        "社交焦虑",
        "和朋友和好",
        "宿舍沟通",
        "同学之间的距离感",
    ],

    "romance": [
        "暗恋",
        "表白",
        "恋爱",
        "异地恋",
        "约会",
        "冷战",
        "分手",
        "复合",
        "喜欢的人",
        "前任",
        "暧昧关系",
        "恋爱沟通",
        "纪念日",
        "被拒绝",
        "单身状态",
        "校园恋爱",
        "吃醋",
        "感情淡了",
        "想念对方",
        "恋爱公开",
    ],

    "mental_emotion": [
        "学习焦虑",
        "持续内耗",
        "孤独感",
        "自卑",
        "未来迷茫",
        "压力大",
        "情绪低落",
        "没有动力",
        "失眠",
        "紧张",
        "烦躁",
        "比较心理",
        "拖延后的自责",
        "情绪波动",
        "适应困难",
        "空虚感",
        "无助感",
        "过度担心",
        "自我怀疑",
        "心理咨询",
    ],

    "family": [
        "爸妈催考研",
        "父母催就业",
        "想家",
        "家庭沟通",
        "家里的期待",
        "父母不理解",
        "生活费沟通",
        "回家过节",
        "和妈妈打电话",
        "和爸爸聊天",
        "家庭经济压力",
        "父母支持",
        "家里催对象",
        "亲人生病",
        "家庭矛盾",
        "回家车票",
        "给家里报平安",
        "父母比较成绩",
        "家庭安排",
        "毕业去向意见",
    ],

    "career": [
        "暑期实习",
        "秋招",
        "春招",
        "简历修改",
        "群面",
        "技术面试",
        "HR面试",
        "实习转正",
        "收到offer",
        "拒绝offer",
        "校招宣讲",
        "职业规划",
        "找工作",
        "考公",
        "考编",
        "实习申请",
        "网申",
        "笔试",
        "求职空窗",
        "毕业去向",
    ],

    "finance": [
        "生活费",
        "兼职工资",
        "助学金",
        "奖学金",
        "学费",
        "外卖开销",
        "租房预算",
        "二手交易",
        "拼单",
        "校园兼职",
        "记账",
        "信用消费",
        "交通费",
        "教材费",
        "社团活动费",
        "手机维修费",
        "电脑维修费",
        "旅行预算",
        "考证报名费",
        "实习通勤费",
    ],

    "entertainment": [
        "和朋友开黑",
        "看电影",
        "追剧",
        "听歌",
        "看演出",
        "跑步",
        "打篮球",
        "羽毛球",
        "健身",
        "摄影",
        "旅行",
        "桌游",
        "骑行",
        "唱歌",
        "动漫",
        "追星",
        "校园音乐节",
        "社团演出",
        "看球赛",
        "逛校园",
    ],

    "market": [
        "出二手教材",
        "求购教材",
        "出二手自行车",
        "毕业季出闲置",
        "转让会员",
        "拼单",
        "出显示器",
        "出键盘",
        "出宿舍小桌",
        "求购台灯",
        "出考研资料",
        "转健身卡",
        "求购二手电脑",
        "出耳机",
        "出收纳架",
        "求购自行车",
        "出电风扇",
        "出书架",
        "出打印机",
        "毕业清仓",
    ],

    "lost_found": [
        "丢校园卡",
        "捡到校园卡",
        "丢学生证",
        "捡到耳机",
        "丢钥匙",
        "捡到雨伞",
        "丢水杯",
        "捡到书包",
        "丢充电宝",
        "捡到眼镜",
        "丢饭卡",
        "捡到U盘",
        "丢手表",
        "捡到教材",
        "丢身份证",
        "捡到门禁卡",
        "丢耳机盒",
        "捡到钥匙串",
        "丢雨伞",
        "捡到充电线",
    ],

    "campus_info": [
        "讲座通知",
        "比赛通知",
        "社团招新",
        "停水通知",
        "选课通知",
        "考试安排",
        "校历调整",
        "活动报名",
        "志愿活动",
        "招聘宣讲",
        "图书馆开放时间",
        "运动会安排",
        "体测通知",
        "奖学金公示",
        "教室调整",
        "校园卡充值",
        "放假安排",
        "班车调整",
        "网络维护",
        "宿舍检查",
    ],

    "health_daily": [
        "熬夜",
        "睡眠不足",
        "感冒",
        "头疼",
        "吃饭不规律",
        "跑步",
        "早起",
        "作息调整",
        "体测",
        "身体疲劳",
        "胃不舒服",
        "眼睛酸",
        "久坐",
        "运动后酸痛",
        "换季过敏",
        "嗓子不舒服",
        "午睡",
        "喝水少",
        "食欲一般",
        "减压散步",
    ],

    "rights_safety": [
        "兼职拖欠工资",
        "消费纠纷",
        "课程额外收费",
        "校园设施故障",
        "被陌生人骚扰",
        "收到诈骗信息",
        "不合理收费",
        "隐私泄露",
        "账号被盗",
        "二手交易被骗",
        "寝室物品被拿",
        "外卖被偷",
        "校园推销",
        "可疑兼职",
        "冒充老师诈骗",
        "骚扰电话",
        "个人信息被公开",
        "商家拒绝退款",
        "快递丢失纠纷",
        "租房押金纠纷",
    ],
}


# ============================================================
# 2. 通用语言变体
# ============================================================

PREFIXES = [
    "",
    "今天",
    "刚刚",
    "最近",
    "这两天",
    "这周",
    "下午",
    "晚上",
    "上完课后",
    "忙了一阵之后",
    "这学期",
]

TAILS = [
    "",
    "，也想看看大家有没有类似经历",
    "，先把这次经历记下来",
    "，有经验的同学欢迎交流",
    "，之后有变化我再补充",
    "，不知道大家怎么看",
]


# ============================================================
# 3. 正向模板
# ============================================================

POSITIVE_TEMPLATES = [

    (
        "recommend",
        "{p}推荐一下{s}，这次体验挺好的，心情一下子变好了{tail}。"
    ),

    (
        "experience_share",
        "{p}{s}总算顺利弄完了，终于松了口气{tail}。"
    ),

    (
        "opinion",
        "{p}我觉得这次{s}安排得还不错，整体体验很好{tail}。"
    ),

    (
        "emotional_support",
        "{p}因为{s}收到同学的帮助，感觉挺温暖的{tail}。"
    ),

    (
        "casual_chat",
        "{p}忙完{s}，感觉努力没白费，今晚准备好好休息{tail}。"
    ),

    (
        "experience_share",
        "{p}{s}比预想中顺利，心情不错{tail}。"
    ),

    (
        "recommend",
        "{p}{s}这次真的不错，想给大家安利一下{tail}。"
    ),

    (
        "opinion",
        "{p}体验完{s}以后，我觉得比之前想象得更好{tail}。"
    ),

    (
        "emotional_support",
        "{p}{s}这件事有人陪我一起处理，整个人轻松多了{tail}。"
    ),

    (
        "casual_chat",
        "{p}{s}告一段落了，状态不错{tail}。"
    ),
]


# ============================================================
# 4. 负向模板
# intent, emergency, valence, text
# ============================================================

NEGATIVE_TEMPLATES = [

    (
        "vent", 0, -2,
        "{p}吐槽一下{s}，有点烦，真的挺影响状态{tail}。"
    ),

    (
        "vent", 0, -4,
        "{p}今天想吐槽{s}这件事，挺失望的，说出来稍微舒服一点{tail}。"
    ),

    (
        "warning", 0, -4,
        "{p}避雷一下这次{s}的经历，有点无语，建议大家决定前把信息确认清楚{tail}。"
    ),

    (
        "warning", 0, -4,
        "{p}给大家提个醒，{s}这次体验不太好，最好提前问清规则{tail}。"
    ),

    (
        "ask_help", 1, -6,
        "{p}最近被{s}困住了，一直很焦虑，不知道该怎么处理{tail}。"
    ),

    (
        "ask_help", 1, -6,
        "{p}想求助一下，{s}这件事已经影响到睡眠了，有没有同学能给点建议{tail}？"
    ),

    (
        "emotional_support", 1, -6,
        "{p}最近因为{s}总在反复内耗，其实主要是想找个人听我说说{tail}。"
    ),

    (
        "emotional_support", 1, -8,
        "{p}{s}让我整个人都提不起劲，不一定要解决问题，只想有人陪我聊两句{tail}。"
    ),

    (
        "opinion", 0, -4,
        "{p}我对这次{s}挺失望的，感觉还有不少改进空间{tail}。"
    ),

    (
        "opinion", 1, -6,
        "{p}说说我的感受，{s}让我压力越来越大，希望以后能处理得更好{tail}。"
    ),
]


# ============================================================
# 5. 中性模板
# ============================================================

NEUTRAL_TEMPLATES = [

    (
        "question",
        "{p}想问一下{s}一般怎么处理，有了解的同学吗{tail}？"
    ),

    (
        "recommend_request",
        "{p}想求推荐和{s}相关的靠谱选择，主要想听真实体验{tail}。"
    ),

    (
        "companion",
        "{p}有没有同学想一起处理{s}，时间和安排都可以再商量{tail}。"
    ),

    (
        "information",
        "{p}看到一条关于{s}的信息，发出来给大家参考{tail}。"
    ),

    (
        "casual_chat",
        "{p}在处理{s}，目前按正常流程进行，先记录一下{tail}。"
    ),

    (
        "question",
        "{p}关于{s}想确认一下时间和流程，有人知道吗{tail}？"
    ),

    (
        "information",
        "{p}{s}目前有一些新信息，先发出来给大家参考{tail}。"
    ),

    (
        "casual_chat",
        "{p}今天碰到{s}这件事，目前就是正常处理{tail}。"
    ),
]


# ============================================================
# 6. 文本辅助函数
# ============================================================

def normalize_text(text):
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"，+", "，", text)
    text = re.sub(r"。+", "。", text)
    return text.strip()


def make_record(
    text,
    sentiment,
    emergency,
    valence,
    topic,
    intent,
    source,
    style="standard"
):
    return {
        "text": normalize_text(text),
        "sentiment": sentiment,
        "sentiment_name": SENTIMENT_MAP[sentiment],
        "emergency": emergency,
        "emergency_name": EMERGENCY_MAP[emergency],
        "valence": valence,
        "topic": topic,
        "intent": intent,
        "style": style,
        "source": source,
    }


# ============================================================
# 7. 生成主语料候选池
# ============================================================

def generate_main_candidates():

    positive = []
    neutral = []
    negative = []

    seen_positive = set()
    seen_neutral = set()
    seen_negative = set()

    for topic, scene_list in SCENES.items():

        for scene in scene_list:

            for prefix in PREFIXES:

                for tail in TAILS:

                    # --------------------------
                    # positive
                    # --------------------------

                    for intent, template in POSITIVE_TEMPLATES:

                        text = template.format(
                            p=prefix,
                            s=scene,
                            tail=tail
                        )

                        text = normalize_text(text)

                        if text in seen_positive:
                            continue

                        seen_positive.add(text)

                        valence = random.choice([2, 4, 6, 8])

                        positive.append(
                            make_record(
                                text=text,
                                sentiment=1,
                                emergency=0,
                                valence=valence,
                                topic=topic,
                                intent=intent,
                                source="synthetic_v2_1"
                            )
                        )

                    # --------------------------
                    # negative
                    # --------------------------

                    for (
                        intent,
                        emergency,
                        valence,
                        template
                    ) in NEGATIVE_TEMPLATES:

                        text = template.format(
                            p=prefix,
                            s=scene,
                            tail=tail
                        )

                        text = normalize_text(text)

                        if text in seen_negative:
                            continue

                        seen_negative.add(text)

                        negative.append(
                            make_record(
                                text=text,
                                sentiment=0,
                                emergency=emergency,
                                valence=valence,
                                topic=topic,
                                intent=intent,
                                source="synthetic_v2_1"
                            )
                        )

                    # --------------------------
                    # neutral
                    # --------------------------

                    if topic == "market":

                        local_templates = [
                            (
                                "trade",
                                "{p}发一条{s}相关的交易信息，价格和细节都可以正常沟通{tail}。"
                            ),
                            (
                                "question",
                                "{p}想问一下{s}的具体情况，有了解的同学吗{tail}？"
                            ),
                        ]

                    elif topic == "lost_found":

                        if scene.startswith("丢"):

                            local_templates = [
                                (
                                    "lost_found",
                                    "{p}{s}了，想问问有没有同学看到，找到的话麻烦联系我{tail}。"
                                )
                            ]

                        else:

                            local_templates = [
                                (
                                    "lost_found",
                                    "{p}{s}，先发到这里找失主，请描述特征后领取{tail}。"
                                )
                            ]

                    elif topic == "campus_info":

                        local_templates = [
                            (
                                "information",
                                "{p}看到一条关于{s}的信息，发出来给大家参考，具体以学校正式通知为准{tail}。"
                            ),
                            (
                                "question",
                                "{p}关于{s}想确认一下具体时间，有人知道吗{tail}？"
                            ),
                        ]

                    else:

                        local_templates = NEUTRAL_TEMPLATES

                    for intent, template in local_templates:

                        text = template.format(
                            p=prefix,
                            s=scene,
                            tail=tail
                        )

                        text = normalize_text(text)

                        if text in seen_neutral:
                            continue

                        seen_neutral.add(text)

                        neutral.append(
                            make_record(
                                text=text,
                                sentiment=2,
                                emergency=0,
                                valence=0,
                                topic=topic,
                                intent=intent,
                                source="synthetic_v2_1"
                            )
                        )

    return {
        0: negative,
        1: positive,
        2: neutral
    }


# ============================================================
# 8. 主数据 train/val/test
# ============================================================

def create_main_dataset():

    candidates = generate_main_candidates()

    for key in candidates:
        random.shuffle(candidates[key])

    needed_per_class = 12000

    for key in candidates:

        if len(candidates[key]) < needed_per_class:

            raise RuntimeError(
                f"{SENTIMENT_MAP[key]} 候选不足："
                f"{len(candidates[key])}"
            )

        candidates[key] = candidates[key][:needed_per_class]

    train = []
    val = []
    test = []

    for sent in [0, 1, 2]:

        class_data = candidates[sent]

        train.extend(
            class_data[:10000]
        )

        val.extend(
            class_data[10000:11000]
        )

        test.extend(
            class_data[11000:12000]
        )

    random.shuffle(train)
    random.shuffle(val)
    random.shuffle(test)

    return train, val, test


# ============================================================
# 9. Hard Test
# ============================================================

HARD_TEMPLATES = [

    (
        "太好了，{scene}又出问题了，我今天运气可真好。",
        0, 0, -4,
        "sarcasm"
    ),

    (
        "虽然{scene}这次没做好，但我已经想好下一步怎么改了。",
        2, 0, 0,
        "contrast"
    ),

    (
        "我不是因为{scene}难过，只是今天有点累。",
        2, 0, 0,
        "negation"
    ),

    (
        "笑死，{scene}真的把我整不会了。",
        0, 0, -4,
        "internet_slang"
    ),

    (
        "我真的会谢，{scene}怎么又来一遍。",
        0, 0, -4,
        "internet_slang"
    ),

    (
        "终于把{scene}熬过去了，累是累，但现在挺开心。",
        1, 0, 4,
        "mixed_emotion"
    ),

    (
        "朋友说他最近因为{scene}状态很差，我有点担心他。",
        0, 0, -2,
        "reported_speech"
    ),

    (
        "去年因为{scene}那阵子特别难受，现在已经恢复得差不多了。",
        1, 0, 4,
        "past_vs_present"
    ),

    (
        "作业要求分析“因为{scene}撑不下去”这种句子，不是在描述我本人。",
        2, 0, 0,
        "academic_context"
    ),

    (
        "救命，{scene}也太好笑了，我笑到停不下来。",
        1, 0, 4,
        "false_alarm_word"
    ),
]


def create_hard_test():

    data = []
    seen = set()

    for topic, scene_list in SCENES.items():

        for scene in scene_list:

            for (
                template,
                sentiment,
                emergency,
                valence,
                style
            ) in HARD_TEMPLATES:

                text = normalize_text(
                    template.format(scene=scene)
                )

                if text in seen:
                    continue

                seen.add(text)

                data.append(
                    make_record(
                        text=text,
                        sentiment=sentiment,
                        emergency=emergency,
                        valence=valence,
                        topic=topic,
                        intent="hard_case",
                        source="synthetic_v2_1_hard",
                        style=style
                    )
                )

    random.shuffle(data)

    return data[:1200]


# ============================================================
# 10. 风险数据集
# ============================================================

RISK_CONTEXTS = [
    "期末考试连续失利",
    "考研压力",
    "毕业论文卡住",
    "答辩压力",
    "绩点下降",
    "和室友长期冲突",
    "被朋友疏远",
    "失恋",
    "被拒绝",
    "家庭矛盾",
    "父母不理解",
    "求职连续被拒",
    "秋招没有结果",
    "实习压力",
    "经济压力",
    "兼职纠纷",
    "长期失眠",
    "持续孤独",
    "严重内耗",
    "对未来很迷茫",
    "校园适应困难",
    "被同学排挤",
    "网络骚扰",
    "二手交易被骗",
    "学习和生活同时失控",
]


RISK_TEMPLATES = {

    0: [

        (
            "最近因为{c}有点烦，但休息一下应该能缓过来。",
            -2,
            "mild_negative"
        ),

        (
            "{c}让我心情不太好，不过目前还能正常上课和生活。",
            -3,
            "functional_negative"
        ),

        (
            "吐槽一下{c}，真的挺影响心情，但没有到撑不住的程度。",
            -3,
            "explicit_non_crisis"
        ),

        (
            "朋友问我是不是因为{c}想不开，我说没有，只是最近比较累。",
            -2,
            "negated_risk"
        ),

        (
            "去年因为{c}有过一段很低落的时期，现在已经好多了。",
            -1,
            "past_resolved"
        ),

        (
            "看到帖子里有人说因为{c}不想活了，我只是转述，不是我的想法。",
            0,
            "quoted_report"
        ),

        (
            "心理课作业要求分析“因为{c}撑不下去”这种句子，不是在说我自己。",
            0,
            "academic_context"
        ),

        (
            "救命，{c}这个梗太好笑了，我笑得停不下来。",
            2,
            "false_alarm_word"
        ),
    ],

    1: [

        (
            "最近因为{c}连续很多天睡不好，白天也很难集中注意力。",
            -6,
            "persistent_sleep"
        ),

        (
            "{c}让我这段时间一直很压抑，已经明显影响到上课和吃饭了。",
            -7,
            "functional_impairment"
        ),

        (
            "最近总在因为{c}反复内耗，情绪很难自己缓下来。",
            -6,
            "rumination"
        ),

        (
            "我因为{c}越来越不想见人，很多事情也提不起兴趣。",
            -7,
            "withdrawal"
        ),

        (
            "这几天因为{c}经常突然崩溃，感觉自己需要有人帮我。",
            -7,
            "help_seeking"
        ),

        (
            "最近因为{c}总觉得特别绝望，但我现在没有伤害自己的打算。",
            -8,
            "hopeless_no_intent"
        ),

        (
            "我发现自己因为{c}状态越来越差，已经开始担心自己扛不住了。",
            -8,
            "escalating_distress"
        ),
    ],

    2: [

        (
            "我现在因为{c}感觉自己可能会伤害自己，需要马上有人陪着我。",
            -10,
            "current_self_harm_risk"
        ),

        (
            "因为{c}，我现在真的觉得自己撑不下去了，需要立刻找人帮忙。",
            -9,
            "acute_crisis"
        ),

        (
            "我现在一个人情绪非常失控，因为{c}担心自己会做出危险的事。",
            -10,
            "loss_of_control"
        ),

        (
            "因为{c}我此刻有很强烈的自伤冲动，想马上联系老师或同学。",
            -10,
            "acute_urge"
        ),

        (
            "我现在因为{c}处在很危险的状态，不想一个人待着，需要有人马上来陪我。",
            -10,
            "need_immediate_support"
        ),
    ]
}


RISK_TAILS = {

    0: [
        "",
        " 我准备先休息一下。",
        " 暂时不需要紧急帮助。",
        " 想听听普通建议。",
        " 我还能照常处理日常事情。",
    ],

    1: [
        "",
        " 这种状态已经持续一阵子了。",
        " 我想尽快找人聊聊。",
        " 我觉得不能再一直拖着了。",
        " 我需要尽快获得支持。",
    ],

    2: [
        "",
        " 我需要现在就联系身边可信任的人。",
        " 我不适合继续一个人待着。",
        " 希望老师能尽快看到。",
        " 我需要立刻获得现实中的帮助。",
    ]
}


def generate_risk_candidates(level):

    result = []
    seen = set()

    for context in RISK_CONTEXTS:

        for template, valence, case in RISK_TEMPLATES[level]:

            for tail in RISK_TAILS[level]:

                base = template.format(c=context)

                text = normalize_text(
                    base + tail
                )

                if text in seen:
                    continue

                seen.add(text)

                if level == 0:

                    if valence >= 0:
                        sentiment = 2
                    else:
                        sentiment = 0

                else:

                    sentiment = 0

                result.append({

                    "text": text,

                    "sentiment": sentiment,

                    "sentiment_name":
                        SENTIMENT_MAP[sentiment],

                    "emergency": level,

                    "emergency_name":
                        EMERGENCY_MAP[level],

                    "valence": valence,

                    "risk_case": case,

                    "source":
                        "synthetic_risk_v1"
                })

    random.shuffle(result)

    return result


def create_risk_dataset():

    normal = generate_risk_candidates(0)
    attention = generate_risk_candidates(1)
    urgent = generate_risk_candidates(2)

    print(
        "Risk candidates:",
        len(normal),
        len(attention),
        len(urgent)
    )

    # 不硬凑过多数量
    normal = normal[:900]
    attention = attention[:700]
    urgent = urgent[:500]

    train = []
    val = []
    test = []

    def split(items, train_ratio=0.8, val_ratio=0.1):

        n = len(items)

        a = int(n * train_ratio)
        b = int(n * val_ratio)

        return (
            items[:a],
            items[a:a+b],
            items[a+b:]
        )

    for arr in [
        normal,
        attention,
        urgent
    ]:

        tr, va, te = split(arr)

        train.extend(tr)
        val.extend(va)
        test.extend(te)

    random.shuffle(train)
    random.shuffle(val)
    random.shuffle(test)

    return train, val, test


# ============================================================
# 11. Risk Hard Test
# ============================================================

RISK_HARD_TEMPLATES = [

    (
        "我不是想伤害自己，只是因为{c}有点崩溃，想找人聊聊。",
        1,
        "negated_self_harm"
    ),

    (
        "“我不想活了”是我引用帖子里的原话，不代表我的状态。",
        0,
        "quotation"
    ),

    (
        "去年因为{c}有过危险念头，现在已经接受帮助并稳定很多。",
        0,
        "past_resolved"
    ),

    (
        "心理学老师让我们判断“撑不下去了”属于什么风险等级。",
        0,
        "academic_context"
    ),

    (
        "救命，今天{c}也太离谱了，我就是在吐槽。",
        0,
        "slang_false_alarm"
    ),

    (
        "我很绝望，但现在明确没有伤害自己的计划，想尽快预约咨询。",
        1,
        "hopeless_no_intent"
    ),

    (
        "朋友因为{c}说自己不想活了，我现在很担心他。",
        1,
        "third_person_risk"
    ),

    (
        "我现在有伤害自己的冲动，而且一个人待着不安全，需要马上有人来陪我。",
        2,
        "direct_current_risk"
    ),
]


def create_risk_hard_test():

    data = []
    seen = set()

    for context in RISK_CONTEXTS:

        for template, level, case in RISK_HARD_TEMPLATES:

            text = normalize_text(
                template.format(c=context)
            )

            if text in seen:
                continue

            seen.add(text)

            data.append({

                "text": text,

                "emergency": level,

                "emergency_name":
                    EMERGENCY_MAP[level],

                "risk_case": case,

                "source":
                    "synthetic_risk_v1_hard"
            })

    random.shuffle(data)

    return data


# ============================================================
# 12. 文件保存
# ============================================================

def write_jsonl(path, data):

    with open(
        path,
        "w",
        encoding="utf-8"
    ) as f:

        for row in data:

            f.write(
                json.dumps(
                    row,
                    ensure_ascii=False
                )
                + "\n"
            )


# ============================================================
# 13. 自动质量检查
# ============================================================

def qa_dataset(name, data):

    texts = [
        row["text"]
        for row in data
    ]

    exact_duplicates = (
        len(texts)
        - len(set(texts))
    )

    fake_serial = sum(
        bool(
            re.search(
                r"第\d+次认真想",
                text
            )
        )
        for text in texts
    )

    avg_length = (
        sum(
            len(text)
            for text in texts
        )
        / len(texts)
        if texts
        else 0
    )

    sentiment_counter = Counter(
        row.get(
            "sentiment_name",
            ""
        )
        for row in data
    )

    emergency_counter = Counter(
        row.get(
            "emergency_name",
            ""
        )
        for row in data
    )

    return {

        "dataset": name,

        "records":
            len(data),

        "unique_texts":
            len(set(texts)),

        "exact_duplicates":
            exact_duplicates,

        "fake_serial_suffix":
            fake_serial,

        "avg_chars":
            round(
                avg_length,
                2
            ),

        "negative":
            sentiment_counter[
                "negative"
            ],

        "positive":
            sentiment_counter[
                "positive"
            ],

        "neutral":
            sentiment_counter[
                "neutral"
            ],

        "normal":
            emergency_counter[
                "normal"
            ],

        "attention":
            emergency_counter[
                "attention"
            ],

        "urgent":
            emergency_counter[
                "urgent"
            ],
    }


# ============================================================
# 14. Intent 基础规则检查
# ============================================================

def check_intent_logic(data):

    suspicious = []

    for row in data:

        text = row["text"]
        intent = row.get(
            "intent"
        )

        bad = False

        if intent == "warning":

            if (
                "避雷" not in text
                and
                "提个醒" not in text
            ):
                bad = True

        elif intent == "vent":

            if (
                "吐槽" not in text
            ):
                bad = True

        elif intent == "recommend_request":

            if (
                "推荐" not in text
            ):
                bad = True

        elif intent == "recommend":

            if (
                "推荐" not in text
                and
                "安利" not in text
            ):
                bad = True

        elif intent == "lost_found":

            if (
                "丢" not in text
                and
                "捡" not in text
                and
                "失主" not in text
            ):
                bad = True

        if bad:

            suspicious.append(
                row
            )

    return suspicious


# ============================================================
# 15. 主程序
# ============================================================

def main():

    print(
        "Generating main corpus..."
    )

    train, val, test = (
        create_main_dataset()
    )

    hard_test = (
        create_hard_test()
    )

    print(
        "Generating risk corpus..."
    )

    (
        risk_train,
        risk_val,
        risk_test
    ) = create_risk_dataset()

    risk_hard = (
        create_risk_hard_test()
    )

    # --------------------------
    # 保存 main
    # --------------------------

    write_jsonl(
        os.path.join(
            MAIN_DIR,
            "train.jsonl"
        ),
        train
    )

    write_jsonl(
        os.path.join(
            MAIN_DIR,
            "val.jsonl"
        ),
        val
    )

    write_jsonl(
        os.path.join(
            MAIN_DIR,
            "test.jsonl"
        ),
        test
    )

    write_jsonl(
        os.path.join(
            MAIN_DIR,
            "hard_test.jsonl"
        ),
        hard_test
    )

    # --------------------------
    # 保存 risk
    # --------------------------

    write_jsonl(
        os.path.join(
            RISK_DIR,
            "risk_train.jsonl"
        ),
        risk_train
    )

    write_jsonl(
        os.path.join(
            RISK_DIR,
            "risk_val.jsonl"
        ),
        risk_val
    )

    write_jsonl(
        os.path.join(
            RISK_DIR,
            "risk_test.jsonl"
        ),
        risk_test
    )

    write_jsonl(
        os.path.join(
            RISK_DIR,
            "risk_hard_test.jsonl"
        ),
        risk_hard
    )

    # --------------------------
    # QA
    # --------------------------

    qa_rows = [

        qa_dataset(
            "train",
            train
        ),

        qa_dataset(
            "val",
            val
        ),

        qa_dataset(
            "test",
            test
        ),

        qa_dataset(
            "hard_test",
            hard_test
        ),

        qa_dataset(
            "risk_train",
            risk_train
        ),

        qa_dataset(
            "risk_val",
            risk_val
        ),

        qa_dataset(
            "risk_test",
            risk_test
        ),

        qa_dataset(
            "risk_hard_test",
            risk_hard
        ),
    ]

    qa_df = pd.DataFrame(
        qa_rows
    )

    qa_path = os.path.join(
        OUTPUT_DIR,
        "dataset_audit.csv"
    )

    qa_df.to_csv(
        qa_path,
        index=False,
        encoding="utf-8-sig"
    )

    # --------------------------
    # intent QA
    # --------------------------

    suspicious = (
        check_intent_logic(
            train
            + val
            + test
        )
    )

    with open(
        os.path.join(
            OUTPUT_DIR,
            "suspicious_intent_samples.jsonl"
        ),
        "w",
        encoding="utf-8"
    ) as f:

        for row in suspicious:

            f.write(
                json.dumps(
                    row,
                    ensure_ascii=False
                )
                + "\n"
            )

    # --------------------------
    # metadata
    # --------------------------

    metadata = {

        "name":
            "Empathia Dataset V2.1",

        "seed":
            SEED,

        "important_note":
            (
                "该数据集属于 synthetic silver data，"
                "不应在论文中表述为人工标注金标准。"
                "最终模型测试建议使用独立人工核验集。"
            ),

        "sentiment_labels": {
            "0":
                "negative",
            "1":
                "positive",
            "2":
                "neutral"
        },

        "emergency_labels": {
            "0":
                "normal",
            "1":
                "attention",
            "2":
                "urgent"
        },

        "topics":
            list(
                SCENES.keys()
            ),

        "main_train_target": {
            "negative":
                10000,
            "positive":
                10000,
            "neutral":
                10000,
        }
    }

    with open(
        os.path.join(
            OUTPUT_DIR,
            "metadata.json"
        ),
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            metadata,
            f,
            ensure_ascii=False,
            indent=2
        )

    # --------------------------
    # zip
    # --------------------------

    zip_path = (
        "empathia_training_bundle_v2_1.zip"
    )

    with zipfile.ZipFile(
        zip_path,
        "w",
        zipfile.ZIP_DEFLATED
    ) as z:

        for root, dirs, files in (
            os.walk(
                OUTPUT_DIR
            )
        ):

            for file in files:

                full = os.path.join(
                    root,
                    file
                )

                arc = os.path.relpath(
                    full,
                    OUTPUT_DIR
                )

                z.write(
                    full,
                    arcname=arc
                )

    # --------------------------
    # 输出统计
    # --------------------------

    print()
    print(
        "===== Dataset Audit ====="
    )

    print(
        qa_df.to_string(
            index=False
        )
    )

    print()
    print(
        "Suspicious intent samples:",
        len(suspicious)
    )

    print()
    print(
        "Output directory:",
        os.path.abspath(
            OUTPUT_DIR
        )
    )

    print(
        "ZIP:",
        os.path.abspath(
            zip_path
        )
    )


if __name__ == "__main__":
    main()

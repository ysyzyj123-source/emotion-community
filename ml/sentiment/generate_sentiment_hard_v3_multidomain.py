import json
import os
import random
import itertools
from collections import Counter, defaultdict

# ============================================================
# Config
# ============================================================

SEED = 20260831
random.seed(SEED)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

OUT_DIR = os.path.join(BASE_DIR, "..", "data", "sentiment")
os.makedirs(OUT_DIR, exist_ok=True)

OUT_FILE = os.path.join(OUT_DIR, "sentiment_hard_v3_multidomain.jsonl")
AUDIT_FILE = os.path.join(OUT_DIR, "sentiment_hard_v3_multidomain_audit.json")

DATASET_VERSION = "sentiment_hard_v3_multidomain_v1"

NEG = "negative"
NEU = "neutral"
POS = "positive"

TARGET_COUNTS = {
    "academic": 500, "life": 400, "romance": 350, "lost_found": 300,
    "help": 250, "market": 200, "game": 200, "family": 200,
    "partner": 150, "protection": 450,
}
assert sum(TARGET_COUNTS.values()) == 3000


def valence_for(sentiment):
    if sentiment == NEG:
        return round(random.uniform(-8.5, -3.0), 2)
    if sentiment == POS:
        return round(random.uniform(3.0, 8.5), 2)
    return round(random.uniform(-1.2, 1.2), 2)


def make_item(text, sentiment, domain, subtype, difficulty="hard", topic=None):
    return {
        "text": text.strip(),
        "sentiment": sentiment,
        "emergency": "normal",
        "emergency_loss_mask": 0,
        "valence": valence_for(sentiment),
        "topic": topic or domain,
        "domain": domain,
        "subtype": subtype,
        "difficulty": difficulty,
        "source": DATASET_VERSION,
    }


def unique(items):
    seen = set()
    result = []
    for x in items:
        x = x.strip()
        if not x:
            continue
        if x not in seen:
            seen.add(x)
            result.append(x)
    return result


def product_pool(templates, **values):
    keys = list(values.keys())
    value_lists = [values[k] for k in keys]
    result = []
    for template in templates:
        for combo in itertools.product(*value_lists):
            mapping = dict(zip(keys, combo))
            try:
                text = template.format(**mapping)
            except KeyError:
                continue
            result.append(text)
    return unique(result)


def choose(pool, count, name):
    pool = unique(pool)
    if len(pool) < count:
        raise RuntimeError(f"[{name}] pool too small: {len(pool)} < {count}")
    random.shuffle(pool)
    return pool[:count]


def add_group(samples, pool, count, sentiment, domain, subtype, difficulty="hard", topic=None):
    selected = choose(pool, count, subtype)
    for text in selected:
        samples.append(make_item(text=text, sentiment=sentiment, domain=domain,
                                 subtype=subtype, difficulty=difficulty, topic=topic))


PREFIX = ["", "今天", "昨天", "刚刚", "最近", "这两天"]

# ============================================================
# 1. Academic 500
# ============================================================
ACADEMIC_EVENTS = ["考研", "考公", "英语四级", "英语六级", "期末考试", "高数考试", "专业课考试", "研究生复试", "保研", "奖学金评选"]
ACADEMIC_FAILURE = ["没考上", "没通过", "没上岸", "被刷了", "失败了", "落选了", "差一点没过"]
ACADEMIC_NEG_FEEL = ["特别难受", "真的很失落", "特别挫败", "心态有点崩", "完全开心不起来", "特别不甘心", "感觉之前都白努力了", "一下子没动力了"]

academic_negative = product_pool([
    "{prefix}{event}{failure}，{feel}", "{prefix}{event}结果出来了，{failure}，{feel}",
    "{prefix}准备这么久的{event}{failure}，{feel}", "{prefix}{event}还是{failure}，现在{feel}",
    "{prefix}看到{event}结果才知道自己{failure}，{feel}", "{prefix}{event}{failure}，感觉未来一下子很迷茫",
], prefix=PREFIX, event=ACADEMIC_EVENTS, failure=ACADEMIC_FAILURE, feel=ACADEMIC_NEG_FEEL)

academic_negative += product_pool([
    "{prefix}{task}被导师打回来了，{feel}", "{prefix}{task}一直卡着做不下去，{feel}",
    "{prefix}{task}又被要求重写，{feel}", "{prefix}{task}没通过，{feel}", "{prefix}{task}出了很大问题，{feel}",
], prefix=PREFIX, task=["毕业论文", "毕业设计", "开题报告", "课程设计", "实验报告", "论文", "答辩"], feel=ACADEMIC_NEG_FEEL)

academic_neutral = product_pool([
    "{prefix}{event}成绩还没出来", "{prefix}还不知道{event}结果", "{prefix}{event}报名还没开始",
    "{prefix}老师还没公布{event}成绩", "{prefix}准备开始复习{event}", "{prefix}{event}下周考试",
    "{prefix}今天没有安排{event}", "{prefix}现在还没开始准备{event}",
], prefix=PREFIX, event=ACADEMIC_EVENTS)

academic_positive = product_pool([
    "{prefix}{event}终于通过了，太好了", "{prefix}{event}没被刷，终于放心了", "{prefix}{event}没挂，松了一口气",
    "{prefix}没想到{event}居然过了", "{prefix}{event}成绩比预想好很多", "{prefix}{event}终于上岸了，特别开心",
], prefix=PREFIX, event=ACADEMIC_EVENTS)

# ============================================================
# 2. Life 400
# ============================================================
LIFE_NEG_EVENT = ["感冒了", "发烧了", "头疼得厉害", "昨晚完全没睡好", "这几天特别累", "最近总是失眠",
                  "宿舍晚上特别吵", "最近胃很不舒服", "今天整个人特别困", "最近作息彻底乱了"]
LIFE_NEG_FEEL = ["特别难受", "整个人没什么精神", "感觉很烦", "状态特别差", "什么都不想干", "真的很不舒服"]
life_negative = product_pool([
    "{prefix}{event}，{feel}", "{prefix}{event}，现在{feel}", "{prefix}{event}，一整天都{feel}", "{prefix}{event}，搞得我{feel}",
], prefix=PREFIX, event=LIFE_NEG_EVENT, feel=LIFE_NEG_FEEL)

LIFE_NEUTRAL_EVENT = ["去食堂吃饭", "准备去洗澡", "刚取完快递", "准备回宿舍", "今天有点降温", "晚上准备早点睡",
                      "刚从超市回来", "今天坐公交去学校", "准备整理一下宿舍", "中午不知道吃什么"]
life_neutral = product_pool([
    "{prefix}{event}", "{prefix}{event}，随便记录一下", "{prefix}{event}，没什么特别的", "{prefix}{event}，就是普通日常",
], prefix=PREFIX, event=LIFE_NEUTRAL_EVENT)

LIFE_POS_EVENT = ["今天睡得特别好", "感冒终于好了", "宿舍今天特别安静", "食堂今天的饭很好吃", "今天精神特别好",
                  "周末休息得很舒服", "今天终于早睡了一次"]
life_positive = product_pool([
    "{prefix}{event}，心情不错", "{prefix}{event}，感觉挺开心的", "{prefix}{event}，今天状态很好",
], prefix=PREFIX, event=LIFE_POS_EVENT)

# ============================================================
# 3. Romance 350
# ============================================================
ROMANCE_NEG_EVENT = ["和对象吵架了", "和对象冷战了", "刚刚分手了", "表白被拒绝了", "对象最近一直不理我",
                     "和男朋友闹矛盾了", "和女朋友闹矛盾了", "前任突然把我删了", "感觉对象越来越冷淡"]
ROMANCE_NEG_FEEL = ["特别难受", "心里很堵", "真的很失落", "不知道怎么办", "最近一直很烦", "感觉特别委屈"]
romance_negative = product_pool([
    "{prefix}{event}，{feel}", "{prefix}{event}，我现在{feel}", "{prefix}{event}，这几天一直{feel}", "{prefix}{event}，越想越{feel}",
], prefix=PREFIX, event=ROMANCE_NEG_EVENT, feel=ROMANCE_NEG_FEEL)

romance_neutral = product_pool([
    "{prefix}最近在和喜欢的人聊天", "{prefix}对象今天有课", "{prefix}我们准备周末见面",
    "{prefix}最近刚认识一个人", "{prefix}想问问大家异地恋一般怎么联系", "{prefix}对象最近比较忙",
    "{prefix}想给对方准备一个生日惊喜", "{prefix}和对象约定周末一起看电影", "{prefix}刚加了喜欢的人的微信",
    "{prefix}对象这周要考试", "{prefix}打算约喜欢的人出来聊聊", "{prefix}和对象商量假期去哪",
    "{prefix}对象给我推荐了一部电影", "{prefix}最近和对象联系不太多", "{prefix}喜欢的人最近好像很忙",
    "{prefix}想了解对方的兴趣爱好", "{prefix}对象这周末有事", "{prefix}和对象约好了下次见面",
    "{prefix}最近在观察喜欢的人", "{prefix}对象刚换了新发型",
], prefix=PREFIX)

ROMANCE_POS_EVENT = ["和对象和好了", "表白成功了", "对象给我准备了惊喜", "和喜欢的人在一起了", "前几天的误会终于说开了", "今天和对象约会特别开心"]
romance_positive = product_pool([
    "{prefix}{event}", "{prefix}{event}，真的很开心", "{prefix}{event}，心情特别好",
], prefix=PREFIX, event=ROMANCE_POS_EVENT)

# ============================================================
# 4. Lost/Found 300
# ============================================================
ITEMS = ["校园卡", "学生证", "身份证", "钥匙", "耳机", "手机", "雨伞", "水杯", "充电宝", "书"]
lost_negative = product_pool([
    "{prefix}我的{item}丢了，特别着急", "{prefix}{item}找不到了，心里很急", "{prefix}好像把{item}弄丢了，真的很烦",
    "{prefix}{item}不见了，希望还能找回来", "{prefix}发现{item}丢了，现在特别担心",
], prefix=PREFIX, item=ITEMS)

found_neutral = product_pool([
    "{prefix}捡到一个{item}，失主可以联系我", "{prefix}在食堂捡到{item}", "{prefix}教室里看到一个没人拿的{item}",
    "{prefix}捡到{item}，不知道是谁的", "{prefix}帮忙发一下，捡到一个{item}",
], prefix=PREFIX, item=ITEMS)

lost_positive = product_pool([
    "{prefix}{item}终于找回来了，太好了", "{prefix}有人把我丢的{item}送回来了", "{prefix}刚找到之前丢的{item}，终于放心了",
], prefix=PREFIX, item=ITEMS)

# ============================================================
# 5. Help 250
# ============================================================
HELP_PROBLEM = ["校园卡突然刷不了了", "选课系统一直进不去", "账号突然登不上了", "报名提交不了",
                "宿舍门打不开了", "文件突然丢了", "系统一直报错", "今天突然没办法请假"]
help_negative = product_pool([
    "{prefix}{problem}，真的急死了，有人能帮帮我吗", "{prefix}{problem}，特别着急，不知道怎么办",
    "{prefix}{problem}，求助，真的很焦虑", "{prefix}{problem}，马上就截止了，快急疯了",
], prefix=PREFIX, problem=HELP_PROBLEM)

HELP_NORMAL = ["校园卡补办流程是什么", "选课在哪里操作", "请假需要找谁", "报销需要什么材料",
               "宿舍维修在哪里申请", "怎么修改系统密码", "奖学金怎么申请", "四六级报名在哪里"]
help_neutral = product_pool([
    "{prefix}想问一下，{problem}", "{prefix}有人知道{problem}吗", "{prefix}请教一下，{problem}", "{prefix}第一次弄，想问问{problem}",
], prefix=PREFIX, problem=HELP_NORMAL)

help_positive = product_pool([
    "{prefix}问题终于解决了，谢谢大家", "{prefix}刚刚已经处理好了，谢谢帮忙",
    "{prefix}按照大家的方法成功解决了", "{prefix}已经弄好了，非常感谢",
], prefix=PREFIX)

# ============================================================
# 6. Market 200
# ============================================================
MARKET_ITEM = ["显示器", "键盘", "耳机", "自行车", "教材", "考研资料", "椅子", "电脑", "会员", "台灯"]
market_neutral = product_pool([
    "{prefix}出一个九成新的{item}", "{prefix}求购一个二手{item}", "{prefix}闲置{item}准备出了",
    "{prefix}有没有人一起拼单买{item}", "{prefix}{item}便宜转", "{prefix}想收一个{item}",
], prefix=PREFIX, item=MARKET_ITEM)

market_negative = product_pool([
    "{prefix}刚买的{item}坏了，真的很烦", "{prefix}买到的{item}有问题，特别生气", "{prefix}{item}被骗了钱，心情很差",
], prefix=PREFIX, item=MARKET_ITEM)

market_positive = product_pool([
    "{prefix}{item}终于卖出去了", "{prefix}终于收到想要的{item}了，很开心", "{prefix}成功拼到{item}了",
], prefix=PREFIX, item=MARKET_ITEM)

# ============================================================
# 7. Game 200
# ============================================================
GAME_EVENT_NEG = ["排位连输好几把", "又掉段了", "副本打了一晚上还是没过", "账号突然出问题了", "匹配到的队友一直挂机", "游戏崩了一晚上"]
game_negative = product_pool([
    "{prefix}{event}，真的很烦", "{prefix}{event}，心态有点崩", "{prefix}{event}，玩得特别难受",
], prefix=PREFIX, event=GAME_EVENT_NEG)

GAME_NEUTRAL = ["游戏今天更新了", "新版本出了", "晚上准备打一会排位", "今天开了新副本", "准备试试新角色",
                "最近在玩一个新游戏", "想看看新版本改了什么"]
game_neutral = product_pool([
    "{prefix}{event}", "{prefix}{event}，随便玩玩", "{prefix}{event}，看看怎么样",
], prefix=PREFIX, event=GAME_NEUTRAL)

GAME_POS = ["终于上分了", "排位连胜了", "副本终于过了", "抽到想要的角色了", "今天队友配合特别好"]
game_positive = product_pool([
    "{prefix}{event}，挺开心的", "{prefix}{event}，今天运气不错",
], prefix=PREFIX, event=GAME_POS)

# ============================================================
# 8. Family 200
# ============================================================
FAMILY_NEG = ["和爸妈吵架了", "爸妈最近一直责备我", "家里人完全不理解我", "父母一直逼我做决定", "和妈妈闹矛盾了", "和爸爸吵起来了"]
family_negative = product_pool([
    "{prefix}{event}，真的很难受", "{prefix}{event}，心里特别烦", "{prefix}{event}，感觉很委屈", "{prefix}{event}，现在完全不想说话",
], prefix=PREFIX, event=FAMILY_NEG)

family_neutral = product_pool([
    "{prefix}爸妈今天给我打电话了", "{prefix}家里问我什么时候回去", "{prefix}妈妈让我周末回家",
    "{prefix}爸爸问了一下最近学习情况", "{prefix}家里今天有人来做客",
    "{prefix}给家里打了个电话", "{prefix}家里在讨论假期安排", "{prefix}爸妈这周末要来看我",
    "{prefix}家里让我帮忙买点东西", "{prefix}爸爸说周末一起吃饭", "{prefix}妈妈问我想吃什么",
    "{prefix}家人这周有个聚会", "{prefix}爸妈想知道我最近的情况", "{prefix}家里在准备过节",
    "{prefix}妈妈让我注意保暖", "{prefix}爸爸提醒我按时吃饭", "{prefix}家里在商量周末的安排",
], prefix=PREFIX)

family_positive = product_pool([
    "{prefix}终于和爸妈把事情说开了", "{prefix}和家里的矛盾终于解决了", "{prefix}爸妈今天特别支持我的决定", "{prefix}今天和家里聊得很开心",
    "{prefix}爸妈理解我了，很感动", "{prefix}和妈妈和好了", "{prefix}家里气氛变得很融洽",
    "{prefix}爸爸说相信我，很暖心", "{prefix}家里终于支持我的选择了", "{prefix}和家人的关系变好了",
], prefix=PREFIX)

# ============================================================
# 9. Partner 150
# ============================================================
PARTNER_ACTIVITY = ["打球", "跑步", "健身", "自习", "吃饭", "看电影", "逛街", "去图书馆", "开黑", "旅行"]
partner_neutral = product_pool([
    "{prefix}想找个人一起{activity}", "{prefix}有没有人一起{activity}", "{prefix}找个{activity}搭子",
    "{prefix}一个人{activity}，想找个伴", "{prefix}周末有人想一起{activity}吗",
], prefix=PREFIX, activity=PARTNER_ACTIVITY)

partner_negative = product_pool([
    "{prefix}最近一个人待着特别孤独，想找个人一起{activity}", "{prefix}最近心情很差，想找个搭子一起{activity}散散心",
], prefix=PREFIX, activity=PARTNER_ACTIVITY)

partner_positive = product_pool([
    "{prefix}终于找到一起{activity}的搭子了", "{prefix}今天和新认识的搭子一起{activity}特别开心", "{prefix}找到同学一起{activity}了，挺开心的",
], prefix=PREFIX, activity=PARTNER_ACTIVITY)

# ============================================================
# 10. Global protection 450
# ============================================================
PROTECT_POS = ["这次没挂科，终于放心了", "还好没有被刷", "没想到居然考上了", "没想到复试真的通过了",
               "差点没过，好在最后过了", "论文没被打回来，终于松了口气", "今天终于收到offer了，特别开心",
               "和对象终于和好了", "之前丢的校园卡找回来了", "感冒终于好了", "问题已经解决了，谢谢大家",
               "终于找到搭子了", "排位终于赢了", "和爸妈把误会说开了"]
protect_positive = product_pool([
    "{prefix}{text}", "{prefix}{text}！", "{prefix}{text}，心情很好",
], prefix=PREFIX, text=PROTECT_POS)

PROTECT_NEU = ["成绩单还没发下来", "实验课还没安排", "这个周末没安排", "班费还没收",
               "团日活动改期了", "快递还没到", "洗衣机在维修", "这周社团没有活动",
               "想了解一下转专业的要求", "教学楼电梯在维护", "打印机没纸了", "饭卡还没充值",
               "查了一下课表", "去教务处问一下", "这周没有晚自习"]
protect_neutral = product_pool([
    "{prefix}{text}", "{prefix}{text}。", "{prefix}{text}，就是问一下",
], prefix=PREFIX, text=PROTECT_NEU)

PROTECT_NEG = ["考试没过，真的很失落", "面试被刷了，特别难受", "和对象吵架了，心里很堵", "校园卡丢了，特别着急",
               "感冒了整个人特别难受", "家里又吵架了，真的很烦", "排位连输，心态崩了", "系统一直出错，马上截止了，急死了",
               "论文被打回来重写，很挫败", "最近一个人特别孤独"]
protect_negative = product_pool([
    "{prefix}{text}", "{prefix}{text}。", "{prefix}{text}，最近状态很差",
], prefix=PREFIX, text=PROTECT_NEG)

# ============================================================
# Assemble
# ============================================================
samples = []

add_group(samples, academic_negative, 300, NEG, "学业", "academic_failure_negative")
add_group(samples, academic_neutral, 100, NEU, "学业", "academic_negation_neutral")
add_group(samples, academic_positive, 100, POS, "学业", "academic_negation_positive")

add_group(samples, life_negative, 180, NEG, "生活", "life_negative_state")
add_group(samples, life_neutral, 160, NEU, "生活", "life_neutral_daily")
add_group(samples, life_positive, 60, POS, "生活", "life_positive_recovery")

add_group(samples, romance_negative, 220, NEG, "恋爱", "romance_conflict_negative")
add_group(samples, romance_neutral, 60, NEU, "恋爱", "romance_neutral_context")
add_group(samples, romance_positive, 70, POS, "恋爱", "romance_positive")

add_group(samples, lost_negative, 140, NEG, "失物招领", "lost_item_negative")
add_group(samples, found_neutral, 120, NEU, "失物招领", "found_item_neutral")
add_group(samples, lost_positive, 40, POS, "失物招领", "lost_item_recovered_positive")

add_group(samples, help_negative, 100, NEG, "求助", "urgent_help_negative")
add_group(samples, help_neutral, 130, NEU, "求助", "procedural_help_neutral")
add_group(samples, help_positive, 20, POS, "求助", "help_resolved_positive")

add_group(samples, market_negative, 20, NEG, "市场", "market_problem_negative")
add_group(samples, market_neutral, 150, NEU, "市场", "market_transaction_neutral")
add_group(samples, market_positive, 30, POS, "市场", "market_success_positive")

add_group(samples, game_negative, 60, NEG, "游戏", "game_negative")
add_group(samples, game_neutral, 110, NEU, "游戏", "game_neutral")
add_group(samples, game_positive, 30, POS, "游戏", "game_positive")

add_group(samples, family_negative, 120, NEG, "家庭", "family_conflict_negative")
add_group(samples, family_neutral, 50, NEU, "家庭", "family_neutral")
add_group(samples, family_positive, 30, POS, "家庭", "family_reconciliation_positive")

add_group(samples, partner_negative, 20, NEG, "找搭子", "partner_loneliness_negative")
add_group(samples, partner_neutral, 100, NEU, "找搭子", "partner_request_neutral")
add_group(samples, partner_positive, 30, POS, "找搭子", "partner_found_positive")

add_group(samples, protect_negative, 90, NEG, "全局保护", "global_negative_protection", topic="mixed")
add_group(samples, protect_neutral, 150, NEU, "全局保护", "global_neutral_protection", topic="mixed")
add_group(samples, protect_positive, 210, POS, "全局保护", "global_positive_protection", topic="mixed")

# ============================================================
# Audit
# ============================================================
EXPECTED_TOTAL = 3000
if len(samples) != EXPECTED_TOTAL:
    raise RuntimeError(f"Total mismatch: {len(samples)} != {EXPECTED_TOTAL}")

texts = [item["text"] for item in samples]
duplicate_count = len(texts) - len(set(texts))
if duplicate_count != 0:
    dup_examples = [t for t, c in Counter(texts).items() if c > 1][:20]
    raise RuntimeError(f"Duplicate text found: {duplicate_count}\nExamples: {dup_examples}")

sentiment_counter = Counter(x["sentiment"] for x in samples)
domain_counter = Counter(x["domain"] for x in samples)
subtype_counter = Counter(x["subtype"] for x in samples)

expected_domain_counts = {
    "学业": 500, "生活": 400, "恋爱": 350, "失物招领": 300, "求助": 250,
    "市场": 200, "游戏": 200, "家庭": 200, "找搭子": 150, "全局保护": 450,
}
for domain, expected in expected_domain_counts.items():
    actual = domain_counter.get(domain, 0)
    if actual != expected:
        raise RuntimeError(f"{domain}: {actual} != {expected}")

random.shuffle(samples)

with open(OUT_FILE, "w", encoding="utf-8") as f:
    for item in samples:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")

audit = {
    "dataset_version": DATASET_VERSION, "seed": SEED, "total": len(samples), "duplicate_count": duplicate_count,
    "sentiment_distribution": dict(sentiment_counter),
    "domain_distribution": dict(domain_counter),
    "subtype_distribution": dict(subtype_counter),
    "emergency_training": {"label_written": "normal", "emergency_loss_mask": 0,
                           "reason": "该数据集只用于sentiment targeted repair；emergency能力由risk/risk_hard replay保护"},
    "repair_targets": [
        "学业失败/否定结果误判正向", "生活感冒/疲劳/宿舍冲突等负面表达", "恋爱吵架/冷战/分手负向表达",
        "失物丢失负向 vs 捡到物品中性", "焦急求助负向 vs 普通流程询问中性", "市场交易文本保持中性",
        "游戏事实文本保持中性", "家庭冲突负向表达", "找搭子请求多数保持中性", "全局否定结构、正向恢复和中性反例保护",
    ],
    "warnings": [
        "不得使用12板块300条diagnostic probe参与训练。", "不得使用最终Gold Test参与训练或调参。",
        "V3必须从multitask_bert_v2_final加载。", "不得覆盖v2_final。", "训练后必须同时进行sentiment和emergency回归测试。",
    ],
}
with open(AUDIT_FILE, "w", encoding="utf-8") as f:
    json.dump(audit, f, ensure_ascii=False, indent=2)

print("=" * 72)
print("V3 Multidomain Sentiment Hard Corpus Generated")
print("=" * 72)
print(f"\nOutput : {OUT_FILE}")
print(f"Audit  : {AUDIT_FILE}")
print("\nTOTAL", len(samples))
print("\nDOMAIN DISTRIBUTION")
for domain, count in sorted(domain_counter.items(), key=lambda x: -x[1]):
    print(f"{domain:<12} {count}")
print("\nSENTIMENT DISTRIBUTION")
for sentiment, count in sentiment_counter.items():
    print(f"{sentiment:<10} {count}")
print("\nSUBTYPE DISTRIBUTION")
for subtype, count in sorted(subtype_counter.items(), key=lambda x: -x[1]):
    print(f"{subtype:<40} {count}")
print("\nDUPLICATES", duplicate_count)
print("\nEmergency loss mask:")
print("0 for all targeted samples")
print("\nDone.")

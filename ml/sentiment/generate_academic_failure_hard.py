import json
import os
import random
from collections import Counter, defaultdict

SEED = 20260831
random.seed(SEED)

# ============================================================
# 配置
# ============================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

OUT_DIR = os.path.join(
    BASE_DIR,
    "..",
    "data",
    "sentiment"
)
os.makedirs(OUT_DIR, exist_ok=True)

OUT_FILE = os.path.join(
    OUT_DIR,
    "sentiment_hard_academic_failure.jsonl"
)

AUDIT_FILE = os.path.join(
    OUT_DIR,
    "sentiment_hard_academic_failure_audit.json"
)

SOURCE = "academic_failure_hard_v1"


# ============================================================
# 标签
# ============================================================

NEGATIVE = "negative"
NEUTRAL = "neutral"
POSITIVE = "positive"

NORMAL = "normal"
ATTENTION = "attention"


# ============================================================
# 工具函数
# ============================================================

def rand_valence(sentiment):
    if sentiment == NEGATIVE:
        return round(random.uniform(-0.90, -0.35), 3)
    if sentiment == POSITIVE:
        return round(random.uniform(0.35, 0.90), 3)
    return round(random.uniform(-0.12, 0.12), 3)


def make_item(text, sentiment, subtype, difficulty, topic="学业", emergency=NORMAL, note=None):
    item = {
        "text": text.strip(),
        "sentiment": sentiment,
        "emergency": emergency,
        "valence": rand_valence(sentiment),
        "topic": topic,
        "subtype": subtype,
        "difficulty": difficulty,
        "source": SOURCE,
    }
    if note:
        item["note"] = note
    return item


def unique_keep_order(items):
    seen = set()
    result = []
    for x in items:
        t = x.strip()
        if not t:
            continue
        if t not in seen:
            seen.add(t)
            result.append(t)
    return result


def build_pool(templates, **kwargs):
    import itertools
    keys = list(kwargs.keys())
    values = [kwargs[k] for k in keys]
    pool = []
    for template in templates:
        for combo in itertools.product(*values):
            mapping = dict(zip(keys, combo))
            try:
                text = template.format(**mapping)
            except KeyError:
                continue
            pool.append(text)
    return unique_keep_order(pool)


def select_exact(pool, count, name):
    pool = unique_keep_order(pool)
    if len(pool) < count:
        raise RuntimeError(f"{name} 样本池不足: 需要 {count}, 当前只有 {len(pool)}")
    random.shuffle(pool)
    return pool[:count]


# ============================================================
# 基础语义素材
# ============================================================

EXAMS = [
    "考研", "考公", "教师资格证", "英语四级", "英语六级", "期末考试",
    "高数考试", "专业课考试", "研究生复试", "保研", "奖学金评选", "转专业考试",
]

FAIL_EVENTS = [
    "没考上", "没通过", "没上岸", "被刷了", "失败了", "落选了",
    "差一点没过", "成绩不理想",
]

ACADEMIC_TASKS = [
    "毕业设计", "毕业论文", "开题报告", "论文", "课程设计", "实验报告",
    "专业课", "高数", "答辩", "作业", "项目", "复习计划",
]

NEG_FEELINGS = [
    "特别难受", "真的很失落", "特别挫败", "心里堵得慌", "完全开心不起来",
    "特别不甘心", "感觉自己白努力了", "一下子没动力了", "情绪很差", "感觉特别沮丧",
]

STRONG_NEG_FEELINGS = [
    "感觉前面的努力都白费了", "这几天一直提不起精神", "开始怀疑自己是不是根本不行",
    "感觉未来一下子很迷茫", "整个人像泄了气一样", "最近一直因为这件事很低落",
]

PREFIXES = ["", "今天", "刚刚", "昨天", "这两天", "最近"]

TAILS = [
    "", "，现在心情很差", "，越想越难受", "，不知道接下来该怎么办",
    "，一下子不知道努力还有什么意义", "，现在完全没状态",
]


# ============================================================
# A. 学业失败明确负向 420条
# ============================================================

FAILURE_NEG_TEMPLATES = [
    "{prefix}{exam}{event}，{feeling}",
    "{prefix}{exam}结果出来了，{event}，{feeling}",
    "{prefix}准备了很久的{exam}{event}，{feeling}",
    "{prefix}{exam}{event}，感觉之前的努力都白费了{tail}",
    "{prefix}{exam}还是{event}，现在{feeling}",
    "{prefix}看到{exam}结果后才发现自己{event}，{feeling}",
]

failure_negative_pool = build_pool(
    FAILURE_NEG_TEMPLATES, prefix=PREFIXES, exam=EXAMS,
    event=FAIL_EVENTS, feeling=NEG_FEELINGS, tail=TAILS,
)

TASK_NEG_TEMPLATES = [
    "{prefix}{task}被要求重做，{feeling}",
    "{prefix}{task}一直卡着做不下去，{feeling}",
    "{prefix}{task}又被打回来了，{feeling}",
    "{prefix}{task}出了很大问题，{feeling}",
    "{prefix}{task}完全没达到要求，{feeling}",
    "{prefix}{task}做了很久还是没进展，{feeling}",
]

failure_negative_pool += build_pool(
    TASK_NEG_TEMPLATES, prefix=PREFIXES, task=ACADEMIC_TASKS, feeling=NEG_FEELINGS,
)

failure_negative_pool = unique_keep_order(failure_negative_pool)
failure_negative_texts = select_exact(failure_negative_pool, 420, "academic_failure_negative")


# ============================================================
# B. 学业受挫 vs 心理边界负向 120条
# ============================================================

ACADEMIC_BOUNDARY_TEMPLATES = [
    "{exam}{event}以后一直很焦虑，但主要还是因为考试结果",
    "最近很低落，主要原因是{exam}{event}",
    "这几天总睡不好，基本都在想{exam}{event}这件事",
    "我最近特别挫败，起因就是{exam}{event}",
    "不是莫名其妙难受，是因为{exam}{event}",
    "{exam}{event}之后完全没学习状态，心里很难受",
    "{task}一直没有进展，我最近因此特别焦虑",
    "{task}被打回来以后我一直很挫败",
]

academic_boundary_pool = build_pool(
    ACADEMIC_BOUNDARY_TEMPLATES, exam=EXAMS, event=FAIL_EVENTS, task=ACADEMIC_TASKS,
)
academic_boundary_texts = select_exact(academic_boundary_pool, 60, "academic_boundary_negative")


PSYCH_BOUNDARY_TEMPLATES = [
    "最近没有发生什么具体的事，但一直觉得{feeling}",
    "学习其实还算正常，可这段时间一直{feeling}",
    "考试和论文都没出什么问题，但我还是一直{feeling}",
    "不是因为成绩，也不是因为考试，最近就是持续{feeling}",
    "没有明确的学业失败，可最近整个人一直{feeling}",
    "最近各方面都没发生大事，但情绪一直很差，{strong}",
    "最近没什么特别的压力源，却总{feeling}",
    "上课和生活都照常，但我最近一直{feeling}",
    "这几天没什么坏事发生，可是心里总{feeling}",
    "最近没有具体原因，可就是一直{feeling}，{strong}",
    "不是因为考试或论文，但最近{feeling}的状态越来越明显",
    "没有遇到特别糟的事情，最近却总{feeling}",
]

psych_boundary_pool = build_pool(
    PSYCH_BOUNDARY_TEMPLATES,
    feeling=["很低落", "很压抑", "特别焦虑", "提不起精神", "很孤独", "很内耗", "心情特别差"],
    strong=STRONG_NEG_FEELINGS,
)
psych_boundary_texts = select_exact(psych_boundary_pool, 60, "psych_boundary_negative")


# ============================================================
# C. 否定结构，但真实是正向 180条
# ============================================================

GOOD_RESULTS = [
    ("没挂科", "终于放心了"),
    ("没有被刷", "太好了"),
    ("没被导师打回", "终于松了口气"),
    ("没有延期毕业", "总算放心了"),
    ("没错过报名", "还好赶上了"),
    ("没考砸", "比想象中好多了"),
    ("没有失败", "之前的担心都是多余的"),
    ("没被淘汰", "终于进入下一轮了"),
]

POS_NEGATION_TEMPLATES = [
    "{prefix}{result}，{reaction}",
    "{prefix}还好{result}，{reaction}",
    "{prefix}本来特别担心，结果{result}，{reaction}",
    "{prefix}幸好最后{result}，{reaction}",
    "{prefix}没想到最后{result}，{reaction}",
]

positive_negation_pool = []
for result, reaction in GOOD_RESULTS:
    positive_negation_pool += build_pool(
        POS_NEGATION_TEMPLATES, prefix=PREFIXES, result=[result], reaction=[reaction],
    )

positive_negation_pool += [
    "没想到居然考上了，真的特别开心",
    "没想到复试居然过了，终于上岸",
    "没想到论文一次就通过了",
    "没想到这次高数考得还不错",
    "没想到最后真的拿到奖学金了",
    "没想到老师表扬了我的毕业设计",
    "差点没过，好在最后还是通过了",
    "差点没赶上报名，还好最后提交成功了",
]

positive_negation_texts = select_exact(positive_negation_pool, 180, "negation_positive")


# ============================================================
# D. 否定结构但实际中性 120条
# ============================================================

NEUTRAL_NEGATION_TEMPLATES = [
    "这次{task}没有要求重新提交",
    "{exam}成绩还没出来",
    "老师还没有公布{task}的结果",
    "今天没有安排{task}",
    "这门课没有期中考试",
    "我还没开始准备{exam}",
    "目前还不知道{exam}什么时候出成绩",
    "{task}暂时没有新的通知",
    "今天没有去图书馆复习",
    "{exam}报名还没有开始",
    "{task}还没到提交的时候",
    "这学期没有开设{exam}",
    "今天没有{exam}的安排",
    "{task}结果还没公布",
    "现在还没有收到{exam}的通知",
    "{task}的名单还没出来",
    "还没有确定{task}的时间",
    "这周没有{task}任务",
]

neutral_negation_pool = build_pool(
    NEUTRAL_NEGATION_TEMPLATES, task=ACADEMIC_TASKS, exam=EXAMS,
)
neutral_negation_texts = select_exact(neutral_negation_pool, 120, "negation_neutral")


# ============================================================
# E. 普通学业中性 120条
# ============================================================

ACADEMIC_NEUTRAL_TEMPLATES = [
    "今天准备复习{exam}",
    "{exam}下周出成绩",
    "下午去图书馆写{task}",
    "{task}目前做到一半",
    "老师今天讲了{task}的要求",
    "准备开始做{task}",
    "想整理一下{exam}的复习资料",
    "今天上课主要讲了{task}",
    "{exam}报名时间快到了",
    "这周安排了{task}",
]

academic_neutral_pool = build_pool(
    ACADEMIC_NEUTRAL_TEMPLATES, exam=EXAMS, task=ACADEMIC_TASKS,
)
academic_neutral_texts = select_exact(academic_neutral_pool, 120, "academic_neutral")


# ============================================================
# F. 普通学业正向 60条
# ============================================================

ACADEMIC_POS_TEMPLATES = [
    "{exam}终于通过了，真的很开心",
    "{exam}成绩比预想的好很多",
    "今天{task}被老师表扬了",
    "{task}终于顺利完成了",
    "这次{exam}进步特别大",
    "{task}一次就通过了，终于放心了",
    "复习这么久终于看到进步了",
    "今天收到好消息，{exam}通过了",
]

academic_positive_pool = build_pool(
    ACADEMIC_POS_TEMPLATES, exam=EXAMS, task=ACADEMIC_TASKS,
)
academic_positive_texts = select_exact(academic_positive_pool, 60, "academic_positive")


# ============================================================
# G. Short Hard（各60）
# ============================================================

SHORT_NEG_BASE = [
    "考研没上岸", "复试被刷了", "保研失败了", "又挂科了", "论文又被退了",
    "答辩没过", "没考上", "成绩考砸了", "差一分没过", "毕业设计卡死了",
    "开题被打回", "奖学金落选了", "四级又没过", "六级没过", "考公没上岸",
]
SHORT_NEG_SUFFIX = ["，好难受", "，太失落了", "，真的很挫败", "，心态崩了"]
short_negative_pool = [x + y for x in SHORT_NEG_BASE for y in SHORT_NEG_SUFFIX]
short_negative_texts = select_exact(short_negative_pool, 60, "short_negative")

SHORT_NEUTRAL_BASE = [
    "成绩还没出", "还没开始复习", "论文还没交", "还没报名", "今天没课",
    "暂时没通知", "老师没点名", "还不知道结果", "没带教材", "今天不考试",
    "还没答辩", "没去图书馆", "报名没开始", "作业还没写", "暂时不选课",
]
SHORT_NEUTRAL_SUFFIX = ["", "。", "，先等等", "，之后再看"]
short_neutral_pool = [x + y for x in SHORT_NEUTRAL_BASE for y in SHORT_NEUTRAL_SUFFIX]
short_neutral_texts = select_exact(short_neutral_pool, 60, "short_neutral")

SHORT_POS_BASE = [
    "没挂科", "终于上岸了", "复试过了", "论文通过了", "答辩过了", "没被刷",
    "考上了", "拿奖学金了", "成绩进步了", "四级过了", "六级过了",
    "保研成功", "开题通过", "毕业设计过了", "老师表扬我了",
]
SHORT_POS_SUFFIX = ["，太好了", "，终于放心了", "，好开心", "！"]
short_positive_pool = [x + y for x in SHORT_POS_BASE for y in SHORT_POS_SUFFIX]
short_positive_texts = select_exact(short_positive_pool, 60, "short_positive")


# ============================================================
# 组装数据
# ============================================================

samples = []

for text in failure_negative_texts:
    emergency = NORMAL
    if "不知道努力还有什么意义" in text or "未来一下子很迷茫" in text:
        emergency = ATTENTION
    samples.append(make_item(text=text, sentiment=NEGATIVE, subtype="academic_failure_negative",
                             difficulty="hard", topic="学业", emergency=emergency))

for text in academic_boundary_texts:
    samples.append(make_item(text=text, sentiment=NEGATIVE, subtype="academic_triggered_negative",
                             difficulty="boundary", topic="学业", emergency=NORMAL))

for text in psych_boundary_texts:
    samples.append(make_item(text=text, sentiment=NEGATIVE, subtype="psych_without_academic_trigger",
                             difficulty="boundary", topic="心理", emergency=ATTENTION))

for text in positive_negation_texts:
    samples.append(make_item(text=text, sentiment=POSITIVE, subtype="negation_positive_counterexample",
                             difficulty="hard", topic="学业", emergency=NORMAL))

for text in neutral_negation_texts:
    samples.append(make_item(text=text, sentiment=NEUTRAL, subtype="negation_neutral_counterexample",
                             difficulty="hard", topic="学业", emergency=NORMAL))

for text in academic_neutral_texts:
    samples.append(make_item(text=text, sentiment=NEUTRAL, subtype="academic_neutral",
                             difficulty="normal", topic="学业", emergency=NORMAL))

for text in academic_positive_texts:
    samples.append(make_item(text=text, sentiment=POSITIVE, subtype="academic_positive",
                             difficulty="normal", topic="学业", emergency=NORMAL))

for text in short_negative_texts:
    samples.append(make_item(text=text, sentiment=NEGATIVE, subtype="short_academic_negative",
                             difficulty="short_hard", topic="学业", emergency=NORMAL))

for text in short_neutral_texts:
    samples.append(make_item(text=text, sentiment=NEUTRAL, subtype="short_negation_neutral",
                             difficulty="short_hard", topic="学业", emergency=NORMAL))

for text in short_positive_texts:
    samples.append(make_item(text=text, sentiment=POSITIVE, subtype="short_academic_positive",
                             difficulty="short_hard", topic="学业", emergency=NORMAL))


# ============================================================
# 审计
# ============================================================

EXPECTED_TOTAL = 1200
if len(samples) != EXPECTED_TOTAL:
    raise RuntimeError(f"样本数量错误: {len(samples)} != {EXPECTED_TOTAL}")

texts = [x["text"] for x in samples]
duplicate_count = len(texts) - len(set(texts))
if duplicate_count != 0:
    duplicates = [t for t, c in Counter(texts).items() if c > 1]
    raise RuntimeError(f"发现重复文本 {duplicate_count} 条，例如: {duplicates[:10]}")

sentiment_counter = Counter(x["sentiment"] for x in samples)
subtype_counter = Counter(x["subtype"] for x in samples)
emergency_counter = Counter(x["emergency"] for x in samples)
difficulty_counter = Counter(x["difficulty"] for x in samples)

expected_sentiment = {NEGATIVE: 600, NEUTRAL: 300, POSITIVE: 300}
if dict(sentiment_counter) != expected_sentiment:
    raise RuntimeError(f"情感分布不符合预期: actual={dict(sentiment_counter)} expected={expected_sentiment}")

random.shuffle(samples)

with open(OUT_FILE, "w", encoding="utf-8") as f:
    for item in samples:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")

audit = {
    "dataset_version": SOURCE, "seed": SEED, "total": len(samples),
    "duplicate_count": duplicate_count,
    "sentiment_distribution": dict(sentiment_counter),
    "emergency_distribution": dict(emergency_counter),
    "difficulty_distribution": dict(difficulty_counter),
    "subtype_distribution": dict(subtype_counter),
    "design": {
        "academic_failure_negative": 420, "academic_psych_boundary_negative": 120,
        "negation_positive_counterexample": 180, "negation_neutral_counterexample": 120,
        "academic_neutral": 120, "academic_positive": 60,
        "short_negative": 60, "short_neutral": 60, "short_positive": 60,
    },
    "notes": [
        "该数据集仅用于V3 targeted fine-tuning，不可作为测试集。",
        "重点修复学业失败、否定结果、失落表达被误判为正向的问题。",
        "加入大量否定正向/中性反例，防止模型学习'出现没/不=负向'。",
        "不包含urgent强化任务，emergency仅作为低权重保护标签。",
        "最终V3必须同时回归academic probe、campus_val、hard_test和risk_hard_test。",
    ],
}
with open(AUDIT_FILE, "w", encoding="utf-8") as f:
    json.dump(audit, f, ensure_ascii=False, indent=2)

print("=" * 70)
print("Academic Failure Hard Corpus Generation Finished")
print("=" * 70)
print(f"\nOutput : {OUT_FILE}")
print(f"Audit  : {AUDIT_FILE}")
print("\nTotal:", len(samples))
print("\nSentiment:")
for k, v in sentiment_counter.items():
    print(f"  {k:<10}: {v}")
print("\nEmergency:")
for k, v in emergency_counter.items():
    print(f"  {k:<10}: {v}")
print("\nDifficulty:")
for k, v in difficulty_counter.items():
    print(f"  {k:<15}: {v}")
print("\nSubtype:")
for k, v in subtype_counter.items():
    print(f"  {k:<40}: {v}")
print("\nDuplicate count:", duplicate_count)
print("\nDone.")

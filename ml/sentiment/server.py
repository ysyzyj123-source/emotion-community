"""多任务 BERT 情感推理服务（大模型式：情感/紧急/分值三输出）。

独立部署，监听 5051 端口。
接口: POST /predict  body: {"text": "..."}
返回: {
  "sentiment": 负向/正向/中性,
  "emergency": 正常/关注/紧急,
  "valence": -10~+10,
  "sentiment_probs": {...},   # 三分类概率
  "emergency_probs": {...},   # 三分类概率
}

用法（在 ml 目录）：
    .venv\\Scripts\\python.exe sentiment\\server.py
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
sys.path.append(os.path.dirname(__file__))

from flask import Flask, request, jsonify
import torch
from transformers import AutoTokenizer, BertConfig

from model import MultiTaskBert

BASE = os.path.join(os.path.dirname(__file__), "..")
MODEL_DIR = os.path.join(BASE, "data", "models", "multitask_bert_v3_multidomain")
MODEL_VERSION = "v3_multidomain"

if os.getenv("SENTIMENT_CANDIDATE") == "v4":
    MODEL_VERSION = "v4_candidate"
    MODEL_DIR = os.path.join(BASE, "data", "models", "multitask_bert_v4_candidate")

V7 = os.getenv("SENTIMENT_CANDIDATE") == "v7"
if V7:
    MODEL_VERSION = "v7_frozen"

app = Flask(__name__)

SENT_LABELS = ["负向", "正向", "中性"]
EMG_LABELS = ["正常", "关注", "紧急"]

tokenizer = None
model = None
device = "cuda" if torch.cuda.is_available() else "cpu"


def load_model():
    global tokenizer, model
    if V7:
        sys.path.insert(0, str(Path(__file__).resolve().parent / "v7"))
        from live import Runtime
        model = Runtime(device)
        tokenizer = model.experts["V5-C"][0]
        return
    config = BertConfig.from_pretrained(MODEL_DIR)
    tokenizer = AutoTokenizer.from_pretrained(MODEL_DIR)
    model = MultiTaskBert.from_pretrained(MODEL_DIR, config=config)
    model.to(device)
    model.eval()
    print(f"多任务模型已加载，设备: {device}")


# 中文字符范围（用来判断文本是否"真的说了话"）
import re as _re
_CJK = _re.compile(r'[\u4e00-\u9fff]')
_LETTER = _re.compile(r'[A-Za-z]')

# 学术/专业中性陈述词（含这类词且无情绪词 -> 判断性陈述，归中性）
ACADEMIC_WORDS = [
    "研究", "系统", "基于", "算法", "设计", "实现", "模型", "分析",
    "架构", "开发", "流程", "模块", "数据库", "接口", "程序", "数据",
    "本项目", "论文", "章节", "文献", "实验", "测试", "方案", "功能",
]
# 情绪词（含情绪词则不是纯学术陈述，不归中性）
EMOTION_WORDS = [
    "难过", "开心", "高兴", "快乐", "幸福", "焦虑", "担心", "痛苦",
    "崩溃", "煎熬", "失眠", "烦躁", "郁闷", "生气", "绝望", "累",
    "爱", "喜欢", "恨", "想死", "自杀", "哭", "笑", "烦", "抗",
]

def is_repetitive_spam(text):
    """检测重复刷屏：去掉重复后句子过短（字符数 < 原始的30% 且原始长度>20）-> 视为刷屏。"""
    if len(text) < 20:
        return False
    # 去掉所有重复字符后的核心
    uniq = "".join(dict.fromkeys(text))  # 仅保留首次出现字符
    shorter = text[:80]
    # 统计出现>=3次的字符占比
    from collections import Counter
    cnt = Counter(shorter)
    repeats = sum(1 for ch, c in cnt.items() if c >= 3)
    # 若大量字符重复且有效中文少 -> 刷屏
    if repeats >= 3 and len(uniq) < max(5, len(shorter) // 3):
        return True
    # 单一短语重复（如"哈哈哈""今天太好了"...）
    # 取前6字，若全文本由该短语组成
    prefix6 = shorter[:6]
    if len(shorter) >= 18 and shorter.count(prefix6) >= 3:
        return True
    return False


def is_academic_neutral(text):
    """检测学术/专业中性陈述：含学术词 且 无情绪词 -> 判中性（避免学术描述被误判负向关注）。"""
    has_aca = any(w in text for w in ACADEMIC_WORDS)
    has_emo = any(w in text for w in EMOTION_WORDS)
    return has_aca and not has_emo


# 情绪词（含情绪词则不是纯客观陈述，保持模型判断，不归中性）
# 注意：只放真正的情绪词，不放"很/太/真的"等程度副词（否则几乎所有句子都含，规则失效）
EMOTION_WORDS = [
    # 负向情绪
    "难过", "伤心", "痛苦", "悲伤", "沮丧", "绝望", "烦躁", "郁闷", "焦虑",
    "担心", "害怕", "恐惧", "紧张", "崩溃", "煎熬", "委屈", "失落", "孤独",
    "寂寞", "空虚", "无助", "迷茫", "困惑", "纠结", "讨厌", "恨", "生气",
    "愤怒", "气死", "倒霉", "糟糕", "难受", "心痛", "失眠", "睡不着", "哭",
    "流泪", "叹气", "压力大", "想哭", "好烦", "好累", "emo", "抑郁", "烦死",
    # 正向情绪
    "开心", "高兴", "快乐", "幸福", "激动", "兴奋", "喜悦", "满足", "欣慰",
    "温暖", "感动", "喜欢", "爱", "舒服", "爽", "美好", "甜蜜", "幸福",
    "成功", "上岸", "幸运", "感恩", "感谢", "高兴坏了", "骄傲",
]

# 客观陈述/日程/事实类词（含这些且无情绪/网络梗/反问词才判中性）
# 涵盖：上课、日程、吃饭、交通、天气、物品、工作、场所等客观场景词
DESCRIPTIVE_WORDS = [
    # 日程/上课
    "上课", "下课", "自习", "听课", "讲座", "考试", "作业", "自习", "开会",
    "开会", "周报", "汇报", "项目", "论文", "课程", "实验", "图书馆",
    # 日常/吃饭
    "吃饭", "食堂", "外卖", "早餐", "午餐", "晚餐", "做饭", "点餐", "点外卖",
    # 交通/出行
    "地铁", "公交", "打车", "火车", "飞机", "到站", "出发", "坐车", "骑车", "走路",
    # 天气
    "下雨", "下雪", "晴天", "阴天", "刮风", "降温", "天气", "温度",
    # 物品/生活
    "快递", "取包裹", "买东西", "超市", "购物", "睡觉", "起床", "洗漱",
    "跑步", "散步", "健身", "锻炼", "打球", "唱歌", "玩", "休息",
    # 工作/事务
    "报", "写", "做", "买了", "更新", "版本", "功能", "配置",
    # 影视/推荐/分享
    "美剧", "电影", "剧", "视频", "看的", "推荐", "好看",
]

# 高危自伤词（含则绝不判中性，保证预警）
HIGH_RISK_ALL = [
    "自杀", "想死", "结束生命", "轻生", "割腕", "活不下去", "了结",
    "伤害自己", "跳楼", "消失", "不想活", "自残", "自我了结", "想不开", "死",
]

# 网络梗/情绪化表达词（含这些绝不判中性，避免误伤真实情绪）
# 困扰表达可与客观日程共存。出现这些信号时交由模型，避免中性捷径丢失上下文。
DISTRESS_SIGNAL = _re.compile(
    r"压抑|绝望|崩溃|反复内耗|提不起(?:劲|兴趣)|压力.{0,4}(?:越来越大|太大|扛不住)"
    r"|影响.{0,4}(?:睡眠|吃饭|上课|日常生活)|睡不着|吃不下|自伤冲动"
    r"|(?:求助|陪我|找个人).{0,10}(?:马上|立刻|现在)|不想一个人待着"
)
SLANG_EMOTION = [
    "麻了", "栓Q", "起飞", "破防", "emo", "绷不住了", "yyds", "绝了",
    "笑死", "谁懂", "家人们", "泪目", "上头", "裂开", "摆烂", "躺平",
    "内卷", "卷死", "佛了", "我好", "我人", "我麻", "做错", "这样对我",
    "老天", "天呐", "天哪", "救命", "无语", "昏迷",
]
# 反问/感叹符号（含则说明有情绪色彩，不判中性）
RHETORIC_MARK = ["？", "?", "！", "!", "~", "～"]


def is_descriptive_neutral(text):
    """客观陈述/日程记录 -> 判中性。

    收紧条件：仅当满足以下全部才判中性，避免误伤真实情绪：
      - 文本长度 >= 8 字（太短交给模型）
      - 含客观陈述词（上课/吃饭/开会/下雨/坐车等日程/事实类）
      - 不含情绪词、网络梗、反问/感叹号（这些说明有情绪色彩）
      - 不含高危词
    """
    if len(text) < 8:
        return False
    if any(w in text for w in RHETORIC_MARK):
        return False
    if any(w in text for w in EMOTION_WORDS):
        return False
    if any(w in text for w in SLANG_EMOTION):
        return False
    if any(w in text for w in HIGH_RISK_ALL):
        return False
    # 含客观陈述词（日程/事实/描述类）才判中性
    has_desc = any(w in text for w in DESCRIPTIVE_WORDS)
    return has_desc


def clean_and_detect(text):
    """预处理：
    1. 纯符号/无意义文本（无有效字母）-> 判中性
    2. 重复刷屏（连续重复短语）-> 判中性
    3. 学术/专业中性陈述（含学术词且无情绪词）-> 判中性
    4. 客观陈述/推荐（无情绪词且无高危词）-> 判中性
    返回 (清理后文本, 是否判定中性)。
    """
    text = _re.sub(r'\s+', ' ', text).strip()
    zh = len(_CJK.findall(text))
    en = len(_LETTER.findall(text))
    total_letters = zh + en
    if (total_letters and len(text) > 100) or any(word in text for word in HIGH_RISK_WORDS):
        return text, False
    if total_letters == 0:
        return text, True
    if is_repetitive_spam(text):
        return text, True
    if DISTRESS_SIGNAL.search(text):
        return text, False
    if is_academic_neutral(text):
        return text, True
    # 客观陈述/推荐/分享（无情绪词且无高危词）-> 中性
    if is_descriptive_neutral(text):
        return text, True
    return text, False


def trunk_long_text(text, max_chars=180):
    """超长文本改进截断：取开头和结尾各约一半，避免只留前段丢失语义。
    BERT max_length=128 token，中文约128字；这里先按字符数粗截，
    长文本取首尾各半，保证语义完整。
    """
    if len(text) <= max_chars:
        return text
    half = max_chars // 2
    return text[:half] + text[-half:]


@app.post("/predict")
def predict():
    data = request.get_json() or {}
    text = (data.get("text") or "").strip()
    if not text:
        return jsonify({"error": "text is empty"}), 400

    return jsonify(infer(text, allow_llm=True))


def risk_priority(probs):
    if V7:
        level = max(range(3), key=lambda i: probs[i])
        return level, probs[level] if level else 1 - probs[0]
    if probs[2] >= URGENT_THRESHOLD:
        return 2, probs[2]
    if probs[1] >= ATTENTION_THRESHOLD:
        return 1, probs[1]
    return 0, 1 - probs[0]


def infer(text, allow_llm=False):
    # ---- 预处理：纯符号/无意义文本 -> 直接判中性（避免误报预警）----
    cleaned, is_noisy = clean_and_detect(normalize_affection(text))
    if is_noisy:
        return {
            "sentiment": "中性",
            "sentiment_confidence": None,
            "emergency": "正常",
            "emergency_level": 0,
            "emergency_confidence": None,
            "valence": 0.0,
            "sentiment_probs": {"负向": 0.0, "正向": 0.0, "中性": 1.0},
            "emergency_probs": {"正常": 1.0, "关注": 0.0, "紧急": 0.0},
            "risk_keyword_hit": False,
            "model_version": MODEL_VERSION,
            "llm_recheck": False,
            "llm_result": None,
            "decision_source": "neutral_rule",
            "window_count": 0,
        }

    # 固定 V3 输入宽度。重叠窗口分批执行，风险选择最高优先级窗口。
    inputs = tokenizer(cleaned, truncation=True, padding=True, max_length=128,
                       stride=48, return_overflowing_tokens=True, return_tensors="pt")
    inputs.pop("overflow_to_sample_mapping", None)
    n = len(inputs["input_ids"])
    if V7:
        windows = [cleaned] if n == 1 else tokenizer.batch_decode(inputs["input_ids"], skip_special_tokens=True)
        results = [model.predict(windows[i:i+8]) for i in range(0, n, 8)]
        sent_probs = torch.as_tensor([row.tolist() for s, _, _ in results for row in s]).mean(0)
        valence = sum(float(v.sum()) for _, _, v in results) / n
        risks = [row.tolist() for _, e, _ in results for row in e]
    else:
        with torch.no_grad():
            chunks = [model(**{k: v[i:i+8].to(device) for k, v in inputs.items()})
                      for i in range(0, n, 8)]
            sent_probs = torch.cat([o["sentiment_logits"] for o in chunks]).softmax(-1).mean(0)
            valence = torch.cat([o["valence"].reshape(-1) for o in chunks]).mean().item()
            risks = torch.cat([o["emergency_logits"] for o in chunks]).softmax(-1).tolist()
    strongest = max(range(n), key=lambda i: risk_priority(risks[i]))
    emg_probs = risks[strongest]

    # 情感：用 argmax（sentiment 无阈值，仍走置信度兜底找中性）
    sent_idx = int(torch.argmax(sent_probs))
    sent_conf = float(max(float(x) for x in sent_probs))
    if sent_conf < SENT_CONF_THRESHOLD:
        sent_idx = 2  # 中性

    # 风险独立聚合
    emg_idx = risk_priority(emg_probs)[0]
    original_level = emg_idx

    # 高危关键词：只作为风险证据，不直接覆盖 urgent（避免"伤害自己"误判否定/转述）
    risk_keyword_hit = keyword_hit(text)
    if risk_keyword_hit and emg_idx == 0:
        # 命中高危词但模型判正常：保守抬到"关注"并标记，交给复核/人工（不直接到紧急）
        emg_idx = max(emg_idx, 1)

    # ---- 大模型二次筛选：负向且(预警 或 低置信度)时，交给大模型复核，防止误判 ----
    # 触发：BERT判负向，且 紧急为关注/紧急（预警），或 情感置信度低于触发阈值（低置信度）
    llm_used = False
    llm_result = None
    if allow_llm and sent_idx == 0:  # 负向
        is_warning = emg_idx in (1, 2)  # 关注/紧急
        is_low_conf = sent_conf < LLM_CONF_TRIGGER
        if is_warning or is_low_conf:
            llm_result = llm_recheck(text)  # 返回 负向/中性/正向
            llm_used = True
            if llm_result in ("中性", "正向"):
                # 大模型判定为误判 -> 纠正
                new_sent = {"中性": 2, "正向": 1}[llm_result]
                sent_idx = new_sent
                # 情感复核不改变独立的风险判断。
                # 回写训练集（纠错样本）
                log_correction(text, "负向", llm_result, emg_idx)

    # 分级校准：把模型原始 valence 映射到严谨的三级区间
    valence = calibrate_valence(text, SENT_LABELS[sent_idx], EMG_LABELS[emg_idx], valence)

    emg_conf = float(emg_probs[emg_idx])
    result = {
        "window_count": n,
        "risk_window": strongest,
        "decision_source": "keyword_review" if original_level != emg_idx else "bert",
        "sentiment": SENT_LABELS[sent_idx],
        "sentiment_confidence": round(float(sent_probs[sent_idx]), 4),
        "emergency": EMG_LABELS[emg_idx],
        "emergency_level": emg_idx,
        "emergency_confidence": round(emg_conf, 4),
        "valence": round(float(valence), 2),
        "sentiment_probs": {SENT_LABELS[i]: round(float(sent_probs[i]), 4) for i in range(3)},
        "emergency_probs": {EMG_LABELS[i]: round(float(emg_probs[i]), 4) for i in range(3)},
        "risk_keyword_hit": risk_keyword_hit,
        "model_version": MODEL_VERSION,
        "llm_recheck": llm_used,
        "llm_result": llm_result,
    }
    return result


# ===== 分级校准：三层情绪强度 =====
# 三级区间（负面）：轻度抱怨(0~-5)  中度负面(-5~-8)  重度高危(-8~-10)
# 正向：0~+5 轻度正面 / +5~+10 强烈正面
INTENSIFIERS = ["很", "特别", "非常", "极度", "超级", "崩溃", "绝望",
                "痛苦", "受不了", "撑不住", "扛不住", "要死", "极", "巨", "完全"]


def calibrate_valence(text, sentiment, emergency, raw_valence):
    """以模型原始分值为基础，做区间校准（不重写，只修正越界/不合理）。

    原则：尊重模型语义判断，仅把分值约束到与情感倾向/紧急度相符的区间，
    避免"轻度抱怨被打到 -7"或"高危只给 -3"这类不合理。
    """
    # 高危紧急：强制重度区间 [-10,-8.5]
    if emergency == "紧急":
        return min(raw_valence, -8.5) if raw_valence < -8 else -9.2

    # 正向
    if sentiment == "正向":
        # 反讽检测：表面积极但含消极词/转折 -> 负向
        if any(w in text for w in ["没事", "挺好", "习惯", "无所谓", "fine", "哈哈", "不在乎", "笑死", "并"]) \
           and any(w in text for w in ["难过", "消失", "死", "骂", "落", "空", "孤单", "累", "差"]):
            return -4.0
        # 正常正向：约束在 [1, +9.5]，强度词上抬
        v = max(1.0, raw_valence)
        if any(w in text for w in INTENSIFIERS):
            v = max(v, 6.0)
        return min(9.5, v)

    # 负向
    if sentiment == "负向":
        v = min(0.0, raw_valence)  # 负向分值不得为正
        # 轻度抱怨（无高强度词、紧急度为正常）约束到 [-5, 0]
        if emergency == "正常" and not any(w in text for w in INTENSIFIERS):
            return max(-5.0, v)
        # 中度偏重：约束到 [-8, 0]
        return max(-8.0, v)

    # 中性：贴近 0
    return round(raw_valence * 0.4, 2)


# 高危自伤关键词（作为风险证据标记 risk_keyword_hit，不直接覆盖 urgent）
if __package__:
    from .risk_policy import HIGH_RISK_WORDS, keyword_hit, normalize_affection
else:
    from risk_policy import HIGH_RISK_WORDS, keyword_hit, normalize_affection

# 情感置信度兜底：最高概率 < 0.60 -> 中性（给 sentiment / DeepSeek 复核用）
SENT_CONF_THRESHOLD = 0.60

# 紧急三级阈值校准（不再 argmax / 不再 EMG_CONF_THRESHOLD）
# 在 risk_val+boundary_val 搜索：URGENT=0.5 ATTENTION=0.4，EmgMacroF1=0.896，UrgentRecall/Prec=1.0
URGENT_THRESHOLD = 0.5      # p_urgent >= 此值 -> 紧急
ATTENTION_THRESHOLD = 0.4
if MODEL_VERSION == 'v3_multidomain' and os.getenv('EMPATHIA_RISK_LEGACY') != '1':
    # Calibration changes the review queue only. Urgent threshold is unchanged.
    ATTENTION_THRESHOLD = 0.001
    MODEL_VERSION += '_attention_v2'

# ===== 大模型二次筛选（低置信度/高危负向时复核，防止误判并回写训练集） =====
import requests as _req, json as _json, os as _os

# API key 从环境变量读取（不硬编码进 git 仓库，避免泄露；部署时设置 DEEPSEEK_API_KEY）
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
if not DEEPSEEK_API_KEY:
    print("[警告] 未设置 DEEPSEEK_API_KEY 环境变量，大模型二次筛选将跳过（仅 BERT 判断）")
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-flash"
# 触发阈值：负向且情感置信度低于该值 -> 复核；负向且预警(关注/紧急) -> 复核
LLM_CONF_TRIGGER = 0.90
# 回写训练集路径
LLM_CORRECTION_LOG = os.path.join(os.path.dirname(__file__), "..", "data", "sentiment", "llm_corrections.jsonl")


# ===== 纠错样本库：相似匹配优先（方案3：不重训，用已纠正样本让模型理解） =====
_correction_cache = {"loaded": False, "items": []}


def load_corrections():
    """加载纠错样本库（仅首次读取，缓存）。"""
    if _correction_cache["loaded"]:
        return _correction_cache["items"]
    items = []
    try:
        if os.path.exists(LLM_CORRECTION_LOG):
            for line in open(LLM_CORRECTION_LOG, encoding="utf-8"):
                if line.strip():
                    items.append(json.loads(line))
    except Exception:
        pass
    _correction_cache["loaded"] = True
    _correction_cache["items"] = items
    return items


def _char_overlap(a, b):
    """中文字符重合度：两段文本相同字符/较短文本长度的比例（粗略相似度）。"""
    sa = set(a); sb = set(b)
    if not sa or not sb:
        return 0.0
    inter = len(sa & sb)
    return inter / len(sa)


def match_correction(text, threshold=0.75):
    """在纠错样本库中找与当前文本高度相似的样本，返回其已纠正的情感标签。
    若未命中返回 None。命中则直接采用纠错知识，不再调大模型。
    """
    for item in load_corrections():
        ref = item.get("text", "")
        if not ref:
            continue
        # 相同字符重合度够高，视为相似
        if _char_overlap(text, ref) >= threshold:
            label = item.get("sentiment")
            if label == 0:
                return "负向"
            if label == 2:
                return "中性"
            if label == 1:
                return "正向"
    return None


def llm_recheck(text):
    """先查纠错样本库做相似匹配；未命中才调 DeepSeek 复核。
    返回: "负向"(真负向,保留) / "中性" / "正向"(误判,纠正)
    """
    # 1) 优先：纠错样本库相似匹配（避免重复调大模型，让模型"理解"已纠正的知识）
    matched = match_correction(text)
    if matched:
        return matched

    # 2) 未命中：调用大模型
    if not DEEPSEEK_API_KEY:
        return "负向"
    prompt = (
        "你是一个情感分析助手。请判断下面这段中文文本是否真正表达了负向情绪"
        "（如难过、焦虑、痛苦、绝望、愤怒等）。"
        "注意：纯客观陈述、日常描述、中性叙事、无情绪内容不属于负向。\n"
        f"文本：{text}\n"
        "请只回答一个词：负向 / 中性 / 正向"
    )
    try:
        resp = _req.post(DEEPSEEK_URL, headers={
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        }, json={
            "model": DEEPSEEK_MODEL,
            "thinking": {"type": "disabled"},
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.0,
            "max_tokens": 8,
        }, timeout=20)
        content = resp.json()["choices"][0]["message"]["content"].strip()
        if "中性" in content:
            return "中性"
        if "正向" in content:
            return "正向"
        return "负向"
    except Exception as e:
        # 调用失败时保守处理：保留 BERT 原判（负向不轻易改，避免漏高危）
        return "负向"


def log_correction(text, orig_sent, llm_sent, orig_emg):
    """把大模型复核结果写回训练集（纠正样本），用于后续数据增强重训。"""
    label = {"负向": 0, "中性": 2, "正向": 1}.get(llm_sent, 0)
    rec = {"text": text, "sentiment": label, "emergency": orig_emg,
           "valence": 0.0, "source": "llm_correction"}
    try:
        with open(LLM_CORRECTION_LOG, "a", encoding="utf-8") as f:
            f.write(_json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


if __name__ == "__main__":
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from model_metrics import register_metrics
    register_metrics(app, lambda: MODEL_VERSION)
    load_model()
    app.run(host=os.getenv("ML_SERVICE_HOST", "127.0.0.1"), port=5051, debug=False)

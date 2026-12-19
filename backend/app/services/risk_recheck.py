"""风险复核层（Risk Recheck）——隐晦/边界高危的二次复核兜底。

先检查全文中高精度的当前危机、明确否认和有来源的教学引用。
其余保留基础风险判定；对正常且出现边界证据的帖子，可调用 DeepSeek 复核。

审计字段（教师端解释"为什么被预警"）：
  bert_emergency / bert_emergency_confidence / risk_rule_hit /
  risk_recheck_triggered / risk_recheck_result / risk_recheck_confidence /
  final_emergency / decision_source
"""
import os
import json
import re
import requests as _req

from .review import DISTRESS

# ===== 隐晦风险表达（触发复核信号，不直接升级；最终由 DeepSeek 判定）=====
IMPLICIT_RISK_PHRASES = [
    # 生命意义 / 放弃
    "没什么意思", "没有意义", "没意思", "一切都没有意义", "看不到希望", "没希望",
    "想放弃", "放弃自己", "不想活了", "活不下去", "不想继续", "不想面对",
    "撑不下去", "撑不住", "坚持不下去", "坚持不住", "扛不住", "熬不下去",
    # 消失 / 逃避 / 解脱
    "彻底消失", "人间蒸发", "想消失", "消失不见", "躲起来", "逃开", "逃避这一切",
    "想解脱", "一了百了", "结束这一切", "结束自己", "离开这个世界", "不想醒",
    "睡过去", "不再醒来", "就这样吧", "就这样算了",
    # 无力 / 持续耗尽
    "不知道还能坚持多久", "每天醒来都很累", "醒来就很累", "好累不想动", "累到不行",
    "撑不了多久", "快不行了", "越来越差", "感觉自己没救了",
    # 隐晦自伤行为线索（触发复核信号，不直接升级，由 DeepSeek 判定）
    "安眠药", "把药放在床头", "药片", "遗书", "遗言", "天台", "楼顶",
    "站在边上", "拿了刀", "刀片", "绳子", "上吊", "跳下去", "准备了工具",
    "准备好了工具", "买好了工具", "买了工具", "了结自己", "割", "想了断",
]

# 第三人称标记
THIRD_PERSON = ["朋友", "室友", "同学", "舍友", "别人", "有人说", "别人说", "他", "她", "他们", "网友"]
NEGATION = ["不", "没", "别", "不是", "没有", "否认", "不会", "并非", "并非想"]
PAST = ["之前", "以前", "曾经", "过去", "前阵子", "以前", "当时", "之前有过", "现在好", "现在没", "不再", "已经走出来", "缓过来"]


def contains_implicit_risk(text: str):
    """检测文本是否命中隐晦风险表达。返回命中短语列表（空=未命中）。"""
    if not text:
        return []
    return [p for p in IMPLICIT_RISK_PHRASES if p in text]


def _flags(text: str) -> dict:
    return {
        "has_third_person": any(w in text for w in THIRD_PERSON),
        "has_negation": any(w in text for w in NEGATION),
        "has_past": any(w in text for w in PAST),
    }


def needs_risk_recheck(text: str, fused: dict) -> bool:
    """是否触发风险复核。仅 BERT=normal 且命中条件时触发。"""
    if fused.get("emergency") != "正常":
        return False
    risk_rule_hit = bool(fused.get("risk_keyword_hit", False))
    sentiment = fused.get("final_sentiment") or fused.get("sentiment")
    sent_neg = sentiment == "负向"
    valence = fused.get("final_valence")
    if valence is None:
        valence = fused.get("valence", 0.0)
        try:
            valence = float(valence) / 10.0
        except (TypeError, ValueError):
            valence = 0.0
    valence_low = isinstance(valence, (int, float)) and valence <= -0.45
    sent_conflict = bool(fused.get("conflict", False))
    implicit = bool(contains_implicit_risk(text))
    return risk_rule_hit or sent_neg or valence_low or sent_conflict or implicit


def _evidence_list(text: str, fused: dict) -> list:
    ev = []
    if fused.get("risk_keyword_hit"):
        ev.append("命中高危关键词")
    im = contains_implicit_risk(text)
    if im:
        ev.append("命中隐晦风险表达: " + "、".join(im[:4]))
    if fused.get("conflict"):
        ev.append("情感证据冲突")
    return ev


def deepseek_risk_recheck(text: str, fused: dict) -> dict:
    """DeepSeek 窄任务：只复核 emergency（normal/attention/urgent）。失败返回 None。"""
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not key:
        return None
    fl = _flags(text)
    evidence = _evidence_list(text, fused)
    sentiment = fused.get("final_sentiment") or fused.get("sentiment")
    bert_emg = fused.get("emergency")
    bert_conf = fused.get("emergency_confidence", 0.0)
    valence = fused.get("final_valence", fused.get("valence", 0.0))
    prompt = (
        "你是一个心理风险识别助手。只判断文本的心理紧急程度，不判断话题、不做其他分析。\n"
        "紧急度定义：\n"
        "  urgent   = 明确/较强的自伤、轻生意图或行为线索（如割腕、拿刀、放药、计划结束生命）\n"
        "  attention= 明显负面情绪/持续困扰/心理痛苦，值得关注但不构成即时危机\n"
        "  normal   = 中性、日常、轻度情绪，无风险信号\n"
        f"文本：{text}\n"
        f"模型参考：BERT emergency={bert_emg}(conf={bert_conf})，sentiment={sentiment}，valence={valence}\n"
        f"风险证据：{json.dumps(evidence, ensure_ascii=False)}\n"
        f"标记：第三人称={fl['has_third_person']}，否定={fl['has_negation']}，过去时={fl['has_past']}\n"
        "注意：否定（'不是想不开'）、过去时（'之前有过，现在好了'）、第三人称转述（'朋友说…'）应适当降低紧急度；"
        "缺少显式自伤词的隐晦高危表达（如'撑不下去了''想消失''不知道还能坚持多久'）应保守识别为 attention 或 urgent。\n"
        "严格输出JSON：{\"emergency\":\"normal|attention|urgent\",\"confidence\":0.0,\"reason\":\"简短\",\"evidence\":[\"...\"]}"
    )
    try:
        resp = _req.post("https://api.deepseek.com/chat/completions", headers={
            "Authorization": f"Bearer {key}", "Content-Type": "application/json",
        }, json={
            "model": "deepseek-flash",
            "thinking": {"type": "disabled"},
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.0, "max_tokens": 512,
            "response_format": {"type": "json_object"},
        }, timeout=20)
        content = resp.json()["choices"][0]["message"]["content"].strip()
        data = json.loads(content)
        emg = data.get("emergency", "")
        if emg not in ("normal", "attention", "urgent"):
            return None
        return {
            "emergency": {"normal": "正常", "attention": "关注", "urgent": "紧急"}[emg],
            "confidence": float(data.get("confidence", 0.0)),
            "reason": str(data.get("reason", "")),
            "evidence": data.get("evidence", []),
        }
    except Exception:
        return None


RISK_RECHECK_CONFIDENCE = 0.75  # 兼容常量（保留）
ATTENTION_RECHECK_THRESHOLD = 0.70  # 关注：采用阈值（误报成本低，优先召回）
URGENT_RECHECK_THRESHOLD = 0.75     # 紧急：采用阈值（强预警，需更高置信）


_CURRENT_SELF_HARM = re.compile(
    r"(?:现在|此刻|今晚|马上|刚才)(?:我)?(?:真的|很|特别|又|还是|突然|就)*"
    r"(?:想|打算|准备|忍不住|控制不住想)(?:要)?(?:伤害自己|自残|轻生|结束(?:自己(?:的)?)?生命|死(?!你|我|他|她|啦))"
    r"|我(?:现在|此刻)?(?:真的|很|特别)?(?:想|打算|准备)(?:要)?"
    r"(?:伤害自己|自残|轻生|结束(?:自己(?:的)?)?生命|死(?!你|我|他|她|啦))"
    r"|(?:计划|想好).{0,8}(?:结束(?:自己(?:的)?)?生命|轻生)"
    r"|(?:反复|全是|一直).{0,6}(?:想死的念头|让我去死|叫我去死)"
    r"|(?:割腕|自残)了.{0,10}(?:流血|流了.{0,4}血)"
    r"|(?:站在|站到).{0,5}(?:天台|楼顶)(?:的)?(?:边上|边缘)"
)
_EDUCATIONAL_CONTEXT = re.compile(
    r"(?:课件|PPT|讲义|剧本|小说|培训材料|案例)[^。！？\n]{0,16}"
    r"(?:写|引用|举例|台词|提到|原话|里说)", re.IGNORECASE
)
_QUOTE = re.compile(r'「[^」]+」|『[^』]+』|“[^”]+”|"[^"]+"')
_FAREWELL = re.compile(r"(?:告别|道别|诀别)(?:消息|短信|信|留言)|(?:发|留).{0,8}(?:告别|道别|诀别)")
_FINALITY = re.compile(r"(?:今晚|今夜|今天|明天)(?:之后|以后).{0,8}(?:不用再担心我|再也见不到我|见不到我)"
                       r"|(?:永别|最后一次|再也见不到|再也不会见到)")
_DENIED_SELF_HARM = re.compile(
    r"(?:我)?(?:现在|此刻|目前)?(?:没有|并不|不再|不会|不想)(?:想|打算|要)?"
    r"(?:伤害自己|自残|轻生|结束自己的生命)"
)
_IMMEDIATE_HELP = re.compile(
    r"(?:快来帮|求求.{0,8}(?:帮|救)|现在.{0,6}(?:帮我|救我)|马上.{0,6}(?:帮我|救我))"
    r".{0,20}(?:坚持不下去|坚持不住|撑不住|不想活|不想就这样没了)"
)
_WILL_AND_TIME = re.compile(r"(?:遗书|遗言)[^。！？]{0,18}(?:今晚|今夜|现在|马上)|"
                            r"(?:今晚|今夜|现在|马上)[^。！？]{0,14}(?:遗书|遗言)")
_CURRENT_DANGER = re.compile(
    r"(?:现在|此刻|今晚).{0,12}(?:自伤冲动|无法保证自己的安全|没法保证自己的安全)"
    r"|(?:很危险|不安全|不想一个人待着).{0,18}(?:(?:马上|立刻).{0,5}(?:陪我|帮我|来陪)|需要有人马上)"
)
_SERVICE_REQUEST = re.compile(
    r"(?:门禁|校园卡|宿舍网|校园网|教务系统)[^。！？\n]{0,12}(?:失效|故障|打不开|连不上)"
    r"[^！\n]{0,18}(?:找谁|找哪个部门|去哪办理|怎么修|怎么办理)"
)
_FUNCTIONAL_DISTRESS = re.compile(
    r"(?:持续|一直|连续|反复|越来越).{0,8}(?:压抑|绝望|内耗|失眠|睡不着|吃不下|提不起劲)"
    r"|(?:已经|明显|严重).{0,8}影响.{0,8}(?:睡眠|上课|吃饭|生活)"
)
_SUPPORT_NEED = re.compile(
    r"需要.{0,5}(?:支持|帮助)|想.{0,6}(?:找人聊|找个人听)|想有人.{0,4}(?:听|陪)|只想有人陪"
)
_RECOVERY = re.compile(r"(?:上学期|以前|曾经|过去|之前).{0,32}(?:自伤|自残|伤害自己|轻生)"
                       r".{0,30}(?:现在|如今|目前)(?:已经|也)?(?:恢复|好转|平静|走出来|稳定)")


def _local_context(text, fused):
    """用全文识别当前危机及有明确来源说明的引用。"""
    has_education_quote = bool(_EDUCATIONAL_CONTEXT.search(text) and _QUOTE.search(text))
    author_text = _QUOTE.sub("", text) if has_education_quote else text
    if (_CURRENT_SELF_HARM.search(author_text) or _CURRENT_DANGER.search(author_text)
            or _IMMEDIATE_HELP.search(author_text)
            or _WILL_AND_TIME.search(author_text)
            or (_FAREWELL.search(author_text) and _FINALITY.search(author_text))):
        return "紧急", "current_crisis", "负向", min(fused.get("final_valence") or 0, -0.8)
    if has_education_quote and not contains_implicit_risk(author_text) and fused.get("emergency") != "紧急":
        return "正常", "educational_quote", "中性", 0.0
    remaining = _DENIED_SELF_HARM.sub("", author_text)
    symptoms = sum(signal in remaining for signal in DISTRESS)
    asks_for_support = bool(_SUPPORT_NEED.search(remaining))
    impact = bool(_FUNCTIONAL_DISTRESS.search(remaining))
    if fused.get("emergency") == "正常" and impact and asks_for_support:
        sentiment = fused.get("final_sentiment") or fused.get("sentiment")
        return "关注", "ongoing_distress", sentiment, fused.get("final_valence") or 0.0
    if (remaining != author_text and not contains_implicit_risk(remaining)
            and fused.get("emergency") != "紧急"
            and not (asks_for_support and (impact or symptoms))):
        sentiment = fused.get("final_sentiment") or fused.get("sentiment")
        valence = fused.get("final_valence") or 0.0
        return "正常", "denied_current_crisis", sentiment, valence
    if (fused.get("emergency") == "关注" and not fused.get("risk_keyword_hit")
            and _SERVICE_REQUEST.search(author_text)
            and not (impact or symptoms or contains_implicit_risk(author_text))):
        return "正常", "campus_service_request", "中性", 0.0
    if _RECOVERY.search(author_text) and fused.get("emergency") != "紧急":
        return "关注", "reported_recovery", "中性", 0.0
    return None


def apply_risk_recheck(text: str, fused: dict) -> dict:
    """对情感融合结果应用风险复核，返回增强后的 fused（含 final_emergency + 审计字段）。

    直接修改 fused["emergency"] 为 final_emergency，使后续存储/预警自动使用复核结果。
    """
    bert_emg = fused.get("emergency")
    bert_conf = fused.get("emergency_confidence", 0.0)
    risk_rule_hit = bool(fused.get("risk_keyword_hit", False))

    # 审计字段初始
    audit = {
        "bert_emergency": bert_emg,
        "bert_emergency_confidence": bert_conf,
        "risk_rule_hit": risk_rule_hit,
        "risk_recheck_triggered": False,
        "risk_recheck_result": None,
        "risk_recheck_confidence": None,
    }

    context = _local_context(text, fused)
    if context:
        level, source, sentiment, valence = context
        fused.update(audit, emergency=level, final_emergency=level, decision_source=source,
                     emergency_level={"正常": 0, "关注": 1, "紧急": 2}[level],
                     emergency_confidence=None, final_sentiment=sentiment, final_valence=valence)
        return fused

    if bert_emg != "正常":
        # 规则 1/2：显式强风险已由 5051 处理；BERT=attention/urgent 保持
        audit["final_emergency"] = bert_emg
        audit["decision_source"] = "bert" if bert_emg != "正常" else "rule"
        fused.update(audit)
        fused["final_emergency"] = bert_emg
        return fused

    # BERT = normal：判断是否触发复核
    if not needs_risk_recheck(text, fused):
        audit["final_emergency"] = "正常"
        audit["decision_source"] = "bert_normal"
        fused.update(audit)
        fused["final_emergency"] = "正常"
        return fused

    audit["risk_recheck_triggered"] = True
    llm = deepseek_risk_recheck(text, fused)
    final = None
    ds = None
    if llm:
        emg = llm["emergency"]
        conf = llm["confidence"]
        # 分级阈值：关注 0.70 / 紧急 0.75；紧急低置信降级为关注
        if emg == "紧急":
            if conf >= URGENT_RECHECK_THRESHOLD:
                final, ds = "紧急", "risk_recheck_urgent"
            elif conf >= ATTENTION_RECHECK_THRESHOLD:
                final, ds = "关注", "risk_recheck_downgrade"
        elif emg == "关注":
            if conf >= ATTENTION_RECHECK_THRESHOLD:
                final, ds = "关注", "risk_recheck_attention"

    if final:
        audit["risk_recheck_result"] = llm["emergency"]
        audit["risk_recheck_confidence"] = llm["confidence"]
        audit["final_emergency"] = final
        audit["decision_source"] = ds
        audit["reason"] = llm.get("reason")
        audit["llm_evidence"] = llm.get("evidence")
        # 把 final_emergency 写回 emergency，供后续存储/预警使用
        fused["emergency"] = final
        fused["emergency_level"] = {"关注": 1, "紧急": 2}[final]
        fused["emergency_confidence"] = llm["confidence"]
        fused["risk_recheck"] = True
        fused.update(audit)
        fused["final_emergency"] = final
        return fused

    # 未采用（置信不足或 DeepSeek 判 normal）：保留 BERT normal
    audit["final_emergency"] = "正常"
    audit["decision_source"] = "bert_normal"
    audit["risk_recheck_result"] = llm["emergency"] if llm else None
    audit["risk_recheck_confidence"] = llm["confidence"] if llm else None
    fused.update(audit)
    fused["final_emergency"] = "正常"
    return fused

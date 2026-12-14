"""风险复核层（Risk Recheck）——隐晦/边界高危的二次复核兜底。

定位：BERT V3 冻结后，对"BERT 判 normal 但可能隐含风险"的帖子，用 DeepSeek 做
**窄任务**二次复核 emergency（仅 normal/attention/urgent），提高隐晦风险召回，
同时控制误报。**不动 BERT，不重新训练。**

决策规则（用户确认）：
  1) 显式强风险规则命中 → 按现有规则处理（5051 HIGH_RISK 已抬到 attention）
  2) BERT = attention/urgent → 保持原结果
  3) BERT = normal 且命中隐晦风险复核条件 → DeepSeek Risk Recheck
  4) DeepSeek confidence >= 0.75 → 采用复核结果
  5) 否则 → 保留 BERT normal

审计字段（教师端解释"为什么被预警"）：
  bert_emergency / bert_emergency_confidence / risk_rule_hit /
  risk_recheck_triggered / risk_recheck_result / risk_recheck_confidence /
  final_emergency / decision_source
"""
import os
import json
import requests as _req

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
            "model": "deepseek-chat",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.0, "max_tokens": 80,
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

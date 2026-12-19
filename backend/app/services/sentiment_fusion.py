"""情感决策融合（Sentiment Decision Fusion）。

BERT 主判断 + 高精度情绪证据规则做交叉验证（不是置信度二选一），强冲突触发 DeepSeek 边界复核。
同时修正 valence，保证 sentiment 与 valence 一致。

流程：
  Post → BERT(sentiment, valence) + Sentiment Evidence Rules → 一致性校验
       → 无冲突: BERT 结果
       → 强冲突: DeepSeek 复核 → final_sentiment + final_valence
"""
import os
import json
import re
import requests as _req
from flask import current_app

# ===== 高精度情绪证据规则（来自 300 条 multi-domain probe 发现的系统性缺陷）=====

# 负向证据（强）：出现这些词 → 强烈负向（学业失败/恋爱冲突/生活负面/失物/求助焦急）
NEGATIVE_EVIDENCE = {
    "academic_failure": ["没考上", "没上岸", "被刷", "挂科", "没过", "落榜", "落选", "论文被打回", "没通过", "失败", "考砸"],
    "relationship_conflict": ["分手", "冷战", "吵架", "被拒绝", "不理我", "冷暴力", "被甩", "闹矛盾"],
    "daily_negative": ["感冒了", "难受", "累死了", "睡不着", "室友太吵", "不舒服", "很烦", "有点烦", "很压抑", "很低落"],
    "lost_item": ["丢了", "丢失", "找不到", "遗失", "不见了"],
    "urgent_help": ["帮帮我", "急", "很慌", "特别着急", "好无助", "救救"],
    "hopeless": ["没希望", "活不下去", "绝望", "撑不下去", "一无是处"],
}

# 正向反例证据（强）：出现这些 → 正向（即使含"没/不"）
POSITIVE_COUNTER_EVIDENCE = [
    "没挂科", "没被刷", "没想到考上了", "终于上岸", "通过了", "没白努力",
    "考上了", "拿到offer", "顺利通过", "终于成功", "进步很大", "很开心", "超开心", "特别开心",
]

# 中性反例证据：出现这些 → 中性（否定但非情绪）
NEUTRAL_COUNTER_EVIDENCE = [
    "成绩还没出", "报名还没开始", "还没收到通知", "还没开始", "暂时没通知", "还没公布",
    "还没交", "还没报名", "没课", "没点名", "还不知道结果",
]

_llm_trigger = 0


def _detect_rules(text):
    """返回 (rule_sentiment, strength, matched)。rule_sentiment ∈ 负向/正向/中性/None。"""
    neg_hits = []
    for cat, words in NEGATIVE_EVIDENCE.items():
        for w in words:
            if w in text:
                neg_hits.append(w)
    pos_hits = [w for w in POSITIVE_COUNTER_EVIDENCE if w in text]
    neu_hits = [w for w in NEUTRAL_COUNTER_EVIDENCE if w in text]

    # 优先级：正向反例 > 中性反例 > 负向
    # "没挂科"命中正向反例(没挂科) 也命中负向(挂科)，但"没挂科"语义是正向，正向反例优先
    if pos_hits:
        return "正向", "strong", {"positive": pos_hits}
    if neu_hits:
        return "中性", "strong", {"neutral": neu_hits}
    if neg_hits:
        return "负向", "strong", {"negative": neg_hits}
    return None, "none", {}


def _check_conflict(bert_sent, rule_sent):
    """BERT 与强规则冲突。"""
    if not rule_sent:
        return False
    return bert_sent != rule_sent


def _deepseek_recheck(text, bert_sent, bert_conf, bert_valence, rule_sent, rule_evidence):
    """强冲突时调 DeepSeek 复核情感（只判 positive/neutral/negative）。"""
    global _llm_trigger
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not key:
        return None, None
    _llm_trigger += 1
    prompt = (
        "你是情感分析助手。请判断下面文本的情感（只能选：negative/neutral/positive）。\n"
        f"文本：{text}\n"
        f"模型预测：{bert_sent}(conf={bert_conf})，但语义规则识别到负向证据：{json.dumps(rule_evidence, ensure_ascii=False)}\n"
        "注意区分否定作用对象：'没上岸''没考上'是负向，'没挂科''没想到考上'是正向。\n"
        '严格输出JSON：{"sentiment":"negative|neutral|positive","confidence":0~1,"reason":"简短"}'
    )
    try:
        resp = _req.post("https://api.deepseek.com/chat/completions", headers={
            "Authorization": f"Bearer {key}", "Content-Type": "application/json",
        }, json={
            "model": "deepseek-flash",
            "thinking": {"type": "disabled"},
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.0, "max_tokens": 256,
            "response_format": {"type": "json_object"},
        }, timeout=20)
        content = resp.json()["choices"][0]["message"]["content"].strip()
        data = json.loads(content)
        s = data.get("sentiment", "")
        conf = float(data.get("confidence", 0.0))
        map_s = {"negative": "负向", "neutral": "中性", "positive": "正向"}
        return map_s.get(s), conf
    except Exception:
        return None, None


def sentiment_fusion(text, bert_result):
    result = _fuse_sentiment(text, bert_result)
    valence = result["final_valence"]
    if result["final_sentiment"] == "中性":
        result["final_valence"] = 0.0
    elif abs(valence) <= 0.03:
        if result["decision_source"] == "rule_fallback":
            result["final_valence"] = -0.12 if result["final_sentiment"] == "负向" else 0.12
        else:
            result.update(final_sentiment="中性", final_valence=0.0)
    if (result.get("emergency") == "正常"
            and re.search(r"笑死(?:我)?了|笑出声", text)
            and re.search(r"(?:明天|下次|等会儿)?还(?:想|要|会)(?:继续|一起)?(?:开黑|双排|打游戏|组队)", text)):
        result.update(final_sentiment="中性", final_valence=0.0, decision_source="playful_context")
    return result


def _fuse_sentiment(text, bert_result):
    """情感决策融合入口。bert_result 为 5051 返回。
    返回增强后的结果（含 final_sentiment/final_valence/conflict/decision_source）。"""
    bert_sent = bert_result.get("sentiment")
    bert_conf = bert_result.get("sentiment_confidence", 0.0)
    bert_valence = bert_result.get("valence", 0.0)
    bert_valence_norm = max(-1.0, min(1.0, bert_valence / 10.0)) if bert_valence is not None else 0.0

    rule_sent, strength, rule_evidence = _detect_rules(text)
    conflict = _check_conflict(bert_sent, rule_sent)

    result = dict(bert_result)
    result["rule_sentiment"] = rule_sent
    result["rule_evidence"] = rule_evidence
    result["conflict"] = conflict

    if not conflict:
        # 无冲突 → BERT 结果
        result["final_sentiment"] = bert_sent
        result["final_valence"] = round(bert_valence_norm, 3)
        result["decision_source"] = "bert"
        return result

    # 强冲突 → DeepSeek 复核
    llm_sent, llm_conf = _deepseek_recheck(text, bert_sent, bert_conf, bert_valence, rule_sent, rule_evidence)
    if llm_sent and llm_conf and llm_conf >= 0.7:
        result["final_sentiment"] = llm_sent
        # valence 保守修正：与最终情感一致
        if llm_sent == "负向" and bert_valence_norm > 0:
            result["final_valence"] = round(-abs(bert_valence_norm), 3)
        elif llm_sent == "正向" and bert_valence_norm < 0:
            result["final_valence"] = round(abs(bert_valence_norm), 3)
        else:
            result["final_valence"] = round(bert_valence_norm, 3)
        result["decision_source"] = "sentiment_recheck"
        result["llm_sentiment"] = llm_sent
        result["llm_confidence"] = llm_conf
    else:
        # DeepSeek 失败/低置信 → 保守用规则方向（若规则 strong）
        if strength == "strong" and rule_sent:
            result["final_sentiment"] = rule_sent
            if rule_sent == "负向":
                result["final_valence"] = round(-abs(bert_valence_norm), 3)
            elif rule_sent == "正向":
                result["final_valence"] = round(abs(bert_valence_norm), 3)
            else:
                result["final_valence"] = 0.0
            result["decision_source"] = "rule_fallback"
        else:
            result["final_sentiment"] = bert_sent
            result["final_valence"] = round(bert_valence_norm, 3)
            result["decision_source"] = "bert_keep"
    return result

"""Decision Fusion v2：规则优先 + Semantic 主导 + LDA 动态门控 + 冲突/低置信 uncertain。

层级决策（不固定权重加权）：
① strong business rule -> business category
② Semantic high conf (score>=0.60 & gap>=0.08) -> semantic category
③ LDA valid? (prob>=0.45 & gap>=0.10 & mapping!=low)
④ Semantic/LDA 一致 -> semantic + boost
⑤ Semantic medium (score>=0.45) -> semantic 优先，检查 uncertain
⑥ LDA high conf -> LDA 辅助决定
⑦ uncertain
"""
import os, sys, io, json
import numpy as np

# 注意：不在顶层设置 sys.stdout（避免被 import 时重复包装导致 I/O closed）。
# 需要 UTF-8 输出时，在调用方设置。

BASE = os.path.join(os.path.dirname(__file__), "..")
LABELS = ["学业","恋爱","求职","游戏","家庭","心理","求助","找搭子","失物招领","市场","闲聊","生活"]

# ---- Semantic uncertainty (Fusion v3, LR) ----
LOW_CONF_THRESHOLD = 0.50   # uncertain 判定：top1_prob < 0.50
UNCERTAIN_GAP = 0.08        # uncertain 判定：gap < 0.08
# DeepSeek stronger gate
DEEPSEEK_LOW_CONF = 0.45    # top1 < 0.45 触发 DeepSeek
DEEPSEEK_SMALL_GAP = 0.05   # gap < 0.05 触发 DeepSeek
LDA_VALID_PROB = 0.45
LDA_VALID_GAP = 0.10
LDA_BOOST = 0.15
CAMPUS = os.getenv("EMPATHIA_CAMPUS_RELEASE")
MODEL_VERSION = "topic_campus_frozen" if CAMPUS else "topic_fusion_v3_human_lr"

sys.path.insert(0, os.path.dirname(__file__))
from business_rules import detect_business

from semantic_classifier import MODEL_NAME

_sem_model = None
_centroids = None
_meta = None
_clf = None


def _load_semantic():
    global _sem_model, _centroids, _meta, _clf
    if _sem_model is None:
        from sentence_transformers import SentenceTransformer
        import joblib
        _sem_model = SentenceTransformer(os.getenv("TEXT2VEC_MODEL_PATH") or MODEL_NAME)
        lr_dir = os.path.join(BASE, "data", "models", "topic_semantic_multi", "lr_v2")
        _clf = joblib.load(os.path.join(lr_dir, "clf.joblib"))
        _meta = json.load(open(os.path.join(lr_dir, "meta.json"), encoding="utf-8"))
        if CAMPUS:
            _clf = joblib.load(os.path.join(CAMPUS, "topic.joblib"))
            with open(os.path.join(CAMPUS, "topic.json"), encoding="utf-8") as stream:
                _meta = json.load(stream)
        _centroids = None
    return _sem_model, _centroids, _meta


def _semantic_scores(text):
    """LR 语义分类：返回 {label: prob}，并保留 semantic_top2 信息。"""
    model, cents, meta = _load_semantic()
    emb = model.encode([text], normalize_embeddings=True)[0]
    proba = _clf.predict_proba([emb])[0]
    labels = meta["labels"]
    scores = {labels[i]: float(proba[i]) for i in range(len(labels))}
    return scores


_lda = None
_dict = None
_topic_map = None


def _load_lda():
    global _lda, _dict, _topic_map
    if _lda is None:
        import jieba
        from gensim import corpora
        from gensim.models import LdaModel
        _lda = LdaModel.load(os.path.join(BASE, "data", "models", "topic_lda_v2", "lda.model"))
        _dict = corpora.Dictionary.load(os.path.join(BASE, "data", "models", "topic_lda_v2", "dictionary"))
        _topic_map = json.load(open(os.path.join(BASE, "data", "models", "topic_lda_v2", "topic_map.json"), encoding="utf-8"))
    return _lda, _dict, _topic_map


def _lda_scores(text):
    lda, dictionary, tm = _load_lda()
    import jieba
    stopwords = set("的 了 是 在 和 我 你 他 她 它 也 都 就 很 要 会 能 不 有 好 想 这 那 怎么 什么 一个 今天 晚上 感觉 觉得 吗 啊 呀 吧".split())
    tokens = [w for w in jieba.lcut(text) if w.strip() and w not in stopwords and len(w) > 1]
    bow = dictionary.doc2bow(tokens)
    if not bow:
        return None, None
    dist = lda[bow]
    dist = sorted(dist, key=lambda x: -x[1])
    top_topic, top_prob = dist[0]
    top2_prob = dist[1][1] if len(dist) > 1 else 0.0
    tinfo = tm.get("topics", {}).get(str(top_topic), {})
    cat = tinfo.get("primary_category")
    conf = tinfo.get("mapping_confidence", "low")
    return cat, {"prob": float(top_prob), "gap": float(top_prob - top2_prob), "conf": conf}


def _lda_valid(lda_cat, lda_info):
    if lda_cat is None or lda_info is None:
        return False
    if lda_info["conf"] == "low":
        return False
    if lda_info["prob"] < LDA_VALID_PROB:
        return False
    if lda_info["gap"] < LDA_VALID_GAP:
        return False
    return True


def fusion(text):
    scores = _semantic_scores(text)
    result = _route(text, scores)
    result["secondary_candidates"] = [
        {"category": cat, "probability": round(prob, 4)}
        for cat, prob in sorted(scores.items(), key=lambda item: -item[1])
        if cat != result["final_category"] and prob >= .15
    ][:2]
    rules = (("寻找伙伴", ("搭子", "一起去", "组队")), ("物品交易", ("出闲置", "转卖", "收一个")),
             ("寻求安慰", ("陪我聊", "求安慰", "想找人说说")), ("寻求建议", ("怎么办", "求建议", "该怎么")),
             ("经验分享", ("分享一下", "经验贴", "避坑指南")), ("信息咨询", ("请问", "在哪里", "几点")))
    result["intent_hints"] = [name for name, words in rules if any(w in text for w in words)]
    return result


def _route(text, sem_scores):
    """Fusion v3：Strong Rule 优先 + Human LR Semantic 默认 + LDA 辅助证据 + DeepSeek 边界复核。"""
    # ---- Rule ----
    biz = detect_business(text)
    rule_cat = biz.get("category")
    rule_score = biz.get("score", 0.0)
    rule_strength = "strong" if rule_score >= 0.6 else ("weak" if rule_score > 0 else "none")

    # ---- Semantic (LR) ----
    order = sorted(sem_scores.items(), key=lambda x: -x[1])
    sem_cat, sem_score = order[0]
    sem_top2, sem_top2_score = order[1]
    sem_gap = sem_score - sem_top2_score

    # ---- LDA (辅助证据，不主导) ----
    lda_cat, lda_info = _lda_scores(text)
    lda_valid = _lda_valid(lda_cat, lda_info)
    lda_prob = lda_info["prob"] if lda_info else 0.0
    lda_gap = lda_info["gap"] if lda_info else 0.0
    lda_conf = lda_info["conf"] if lda_info else "low"

    # ===== 两级门控 =====
    # ① Strong business rule 优先
    if rule_strength == "strong" and rule_cat:
        return _result(rule_cat, rule_score, sem_cat, sem_score, lda_cat, lda_prob, lda_conf,
                       rule_cat, rule_score, False, "rule", text, sem_gap)

    # ② LR 高可信：top1>=0.50 且 gap>=0.08 → 直接接受
    uncertain = (sem_score < LOW_CONF_THRESHOLD) or (sem_gap < UNCERTAIN_GAP)
    if not uncertain:
        return _result(sem_cat, sem_score, sem_cat, sem_score, lda_cat, lda_prob, lda_conf,
                       rule_cat, rule_score, False, "semantic_high", text, sem_gap)

    # ③ uncertain 边界：LDA 与 semantic 一致时作为增强证据（不改语义结果）
    if lda_valid and lda_cat == sem_cat:
        return _result(sem_cat, sem_score, sem_cat, sem_score, lda_cat, lda_prob, lda_conf,
                       rule_cat, rule_score, True, "semantic_lda_agree", text, sem_gap)

    # ④ DeepSeek gate：更危险边界才触发
    deepseek_recheck = (
        (rule_strength == "strong" and rule_cat != sem_cat)
        or sem_score < DEEPSEEK_LOW_CONF
        or sem_gap < DEEPSEEK_SMALL_GAP
    )
    if deepseek_recheck:
        llm_cat, llm_conf = deepseek_topic_recheck(text, sem_cat, sem_score, sem_top2, sem_top2_score,
                                                   lda_cat, lda_prob, rule_cat)
        if llm_cat and llm_conf and llm_conf >= LLM_ACCEPT_THRESHOLD:
            return _result(llm_cat, llm_conf, sem_cat, sem_score, lda_cat, lda_prob, lda_conf,
                           rule_cat, rule_score, True, "deepseek_recheck", text, sem_gap)
        # DeepSeek 失败/低置信 → 保持 semantic
        return _result(sem_cat, sem_score, sem_cat, sem_score, lda_cat, lda_prob, lda_conf,
                       rule_cat, rule_score, True, "fusion_low_llm_confidence", text, sem_gap)

    # ⑤ 一般 uncertain 边界（未触发 DeepSeek）→ 记录 uncertain，用 semantic
    return _result(sem_cat, sem_score, sem_cat, sem_score, lda_cat, lda_prob, lda_conf,
                   rule_cat, rule_score, True, "uncertain", text, sem_gap)


def _is_uncertain(sem_score, sem_gap, sem_cat, lda_cat, lda_valid):
    """Fusion v3 uncertain：LR top1<0.50 或 gap<0.08。"""
    return (sem_score < LOW_CONF_THRESHOLD) or (sem_gap < UNCERTAIN_GAP)


def _result(final_cat, final_score, sem_cat, sem_score, lda_cat, lda_prob, lda_conf,
            rule_cat, rule_score, uncertain, decision_source, text="", sem_gap=0.0):
    return {
        "final_category": final_cat,
        "final_score": round(final_score, 4),
        "top1_top2_gap": round(sem_gap, 4),
        "semantic_category": sem_cat,
        "semantic_score": round(sem_score, 4),
        "lda_category": lda_cat,
        "lda_score": round(lda_prob, 4),
        "lda_mapping_confidence": lda_conf,
        "rule_category": rule_cat,
        "rule_score": rule_score,
        "uncertain": uncertain,
        "decision_source": decision_source,
        "model_version": MODEL_VERSION,
    }


# ===================== DeepSeek Topic Recheck =====================
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
LLM_ACCEPT_THRESHOLD = 0.70
LLM_GAP_TRIGGER = 0.03

_llm_calls = {"count": 0, "fail": 0}


def deepseek_topic_recheck(text, sem_cat, sem_score, sem_top2, sem_top2_score,
                           lda_cat, lda_prob, rule_cat):
    """让 DeepSeek 做 12 板块最终裁决（JSON 输出）。返回 (category, confidence) 或 (None,None)。"""
    if not DEEPSEEK_API_KEY:
        return None, None
    _llm_calls["count"] += 1
    candidates = "、".join(LABELS)
    evidence = {
        "text": text,
        "semantic_top1": sem_cat, "semantic_top1_score": round(sem_score, 2),
        "semantic_top2": sem_top2, "semantic_top2_score": round(sem_top2_score, 2),
        "lda_category": lda_cat, "lda_prob": round(lda_prob, 2),
        "rule_category": rule_cat,
    }
    prompt = (
        "你是校园社区板块分类助手。请根据帖子内容和已有的模型证据，判断这条帖子"
        f"最主要应该进入哪个社区板块。候选板块（只能从这些选一个）：{candidates}。\n"
        f"模型证据：{json.dumps(evidence, ensure_ascii=False)}\n"
        "注意：只看板块归属，不要分析情感、风险或紧急程度。\n"
        '请严格输出JSON，格式：{"category":"板块名","confidence":0~1,"reason":"简短理由"}'
    )
    try:
        import requests as _req
        resp = _req.post(DEEPSEEK_URL, headers={
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        }, json={
            "model": "deepseek-flash",
            "thinking": {"type": "disabled"},
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.0,
            "max_tokens": 256,
            "response_format": {"type": "json_object"},
        }, timeout=20)
        content = resp.json()["choices"][0]["message"]["content"].strip()
        data = json.loads(content)
        cat = data.get("category")
        conf = float(data.get("confidence", 0.0))
        if cat in LABELS:
            return cat, conf
        return None, None
    except Exception:
        _llm_calls["fail"] += 1
        return None, None


def fusion_with_llm(text):
    """Fusion v3：DeepSeek 已由 fusion() 内部 gate 处理。直接返回 fusion 结果。"""
    base = fusion(text)
    base["llm_recheck"] = (base["decision_source"] == "deepseek_recheck")
    return base, base["llm_recheck"]


if __name__ == "__main__":
    tests = [
        "期末挂科了要补考",
        "出一个九成新显示器",
        "学生卡丢了求找回",
        "找搭子一起打球",
        "我最近很抑郁提不起兴趣",
        "今天天气不错，去吃饭",
    ]
    for t in tests:
        r, triggered = fusion_with_llm(t)
        print(f"[{t}] -> {r['final_category']} (src={r['decision_source']}, uncertain={r['uncertain']}, llm={triggered})")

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

# ---- 阈值 ----
SEM_HIGH_SCORE = 0.60
SEM_HIGH_GAP = 0.08
SEM_MEDIUM_SCORE = 0.45
SEM_LOW_SCORE = 0.40
SEM_UNCERTAIN_GAP = 0.03
LDA_VALID_PROB = 0.45
LDA_VALID_GAP = 0.10
LDA_BOOST = 0.15
MODEL_VERSION = "topic_fusion_v2"

sys.path.insert(0, os.path.dirname(__file__))
from business_rules import detect_business

from semantic_classifier import MODEL_NAME

_sem_model = None
_centroids = None
_meta = None


def _load_semantic():
    global _sem_model, _centroids, _meta
    if _sem_model is None:
        from sentence_transformers import SentenceTransformer
        _sem_model = SentenceTransformer(MODEL_NAME)
        _centroids = np.load(os.path.join(BASE, "data", "models", "topic_semantic_multi", "centroids_k8_frozen.npy"))
        _meta = json.load(open(os.path.join(BASE, "data", "models", "topic_semantic_multi", "centroid_meta_k8.json"), encoding="utf-8"))
    return _sem_model, _centroids, _meta


def _semantic_scores(text):
    model, cents, meta = _load_semantic()
    emb = model.encode([text], normalize_embeddings=True)[0]
    offsets = meta["category_offsets"]
    scores = {}
    for cat, (s, e) in offsets.items():
        sub = cents[s:e]
        scores[cat] = float(np.max(sub @ emb))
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
    # ---- Rule ----
    biz = detect_business(text)
    rule_cat = biz.get("category")
    rule_score = biz.get("score", 0.0)
    rule_strength = "strong" if rule_score >= 0.6 else ("weak" if rule_score > 0 else "none")

    # ---- Semantic ----
    sem_scores = _semantic_scores(text)
    order = sorted(sem_scores.items(), key=lambda x: -x[1])
    sem_cat, sem_score = order[0]
    sem_top2, sem_top2_score = order[1]
    sem_gap = sem_score - sem_top2_score

    # ---- LDA ----
    lda_cat, lda_info = _lda_scores(text)
    lda_valid = _lda_valid(lda_cat, lda_info)
    lda_prob = lda_info["prob"] if lda_info else 0.0
    lda_gap = lda_info["gap"] if lda_info else 0.0
    lda_conf = lda_info["conf"] if lda_info else "low"

    # ===== 层级决策 =====
    # ① strong business rule
    if rule_strength == "strong" and rule_cat:
        return _result(rule_cat, rule_score, sem_cat, sem_score, lda_cat, lda_prob, lda_conf,
                       rule_cat, rule_score, False, "rule", text, sem_gap)

    # ② Semantic high confidence
    if sem_score >= SEM_HIGH_SCORE and sem_gap >= SEM_HIGH_GAP:
        return _result(sem_cat, sem_score, sem_cat, sem_score, lda_cat, lda_prob, lda_conf,
                       rule_cat, rule_score, False, "semantic_high", text, sem_gap)

    # ③/④ Semantic + LDA agree -> semantic + boost
    if lda_valid and lda_cat == sem_cat:
        boost = sem_score + LDA_BOOST * lda_prob
        return _result(sem_cat, min(boost, 1.0), sem_cat, sem_score, lda_cat, lda_prob, lda_conf,
                       rule_cat, rule_score, False, "semantic_lda_agree", text, sem_gap)

    # ⑤ Semantic medium -> semantic 优先，检查 uncertain
    if sem_score >= SEM_MEDIUM_SCORE:
        # 冲突但语义中置信：若 LDA valid 且低语义，可能让 LDA 辅助；这里 semantic 优先
        uncertain = _is_uncertain(sem_score, sem_gap, sem_cat, lda_cat, lda_valid)
        return _result(sem_cat, sem_score, sem_cat, sem_score, lda_cat, lda_prob, lda_conf,
                       rule_cat, rule_score, uncertain, "semantic_medium", text, sem_gap)

    # ⑥ LDA high confidence -> LDA 辅助决定
    if lda_valid:
        return _result(lda_cat, lda_prob, sem_cat, sem_score, lda_cat, lda_prob, lda_conf,
                       rule_cat, rule_score, False, "lda_assist", text, sem_gap)

    # ⑦ uncertain
    return _result(sem_cat, sem_score, sem_cat, sem_score, lda_cat, lda_prob, lda_conf,
                   rule_cat, rule_score, True, "uncertain", text, sem_gap)


def _is_uncertain(sem_score, sem_gap, sem_cat, lda_cat, lda_valid):
    if sem_score < SEM_LOW_SCORE:
        return True
    if sem_gap < SEM_UNCERTAIN_GAP:
        return True
    if sem_cat != lda_cat and sem_score < SEM_MEDIUM_SCORE + 0.10 and lda_valid:
        return True
    return False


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
            "model": "deepseek-chat",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.0,
            "max_tokens": 80,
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
    """Fusion v2 + DeepSeek Topic Recheck。
    触发：semantic_gap<0.03 且无强业务规则 -> DeepSeek 裁决；conf>=0.70 采用，否则保持 fusion。
    """
    base = fusion(text)
    sem_gap = base.get("top1_top2_gap", 0.0)
    rule_cat = base.get("rule_category")
    rule_score = base.get("rule_score", 0.0)
    strong_rule = rule_cat and rule_score >= 0.6

    needs = (sem_gap < LLM_GAP_TRIGGER) and not strong_rule
    if not needs:
        return base, False

    cat, conf = deepseek_topic_recheck(
        text, base["semantic_category"], base["semantic_score"],
        base.get("semantic_top2", None), 0.0,
        base.get("lda_category"), base.get("lda_score"), rule_cat)
    if cat and conf >= LLM_ACCEPT_THRESHOLD:
        base["final_category"] = cat
        base["decision_source"] = "deepseek_recheck"
        base["llm_recheck"] = True
        base["llm_category"] = cat
        base["llm_confidence"] = round(conf, 2)
    elif cat is None:
        base["decision_source"] = "fusion_llm_fallback"
        base["llm_recheck"] = False
    else:
        base["decision_source"] = "fusion_low_llm_confidence"
        base["llm_recheck"] = True
        base["llm_category"] = cat
        base["llm_confidence"] = round(conf, 2)
    return base, True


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

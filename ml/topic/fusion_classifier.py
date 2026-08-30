"""Decision Fusion：Business Rule + LDA v2 K11 + Transformer Multi-K8 → 最终板块 (topic_fusion_v1)。

规则：
1. 强业务规则优先（找搭子/失物/市场命中 -> rule_score=1.0 高优先）
2. 普通语义型：final = 0.65*semantic + 0.25*lda_eff + 0.10*rule
3. LDA mapping_confidence 降权：high=1.0 / medium=0.7 / low=0.4
4. uncertain：final_top1 < 0.45 或 top1_top2_gap < 0.05
5. 生活不再作为低置信兜底；低置信统一进 uncertain。
"""
import os, sys, io, json
import numpy as np
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

BASE = os.path.join(os.path.dirname(__file__), "..")
LABELS = ["学业","恋爱","求职","游戏","家庭","心理","求助","找搭子","失物招领","市场","闲聊","生活"]

# ---- 权重 ----
W_SEMANTIC = 0.65
W_LDA = 0.25
W_RULE = 0.10
CONF_MAP = {"high": 1.0, "medium": 0.7, "low": 0.4}
UNCERTAIN_FINAL = 0.45
UNCERTAIN_GAP = 0.05
MODEL_VERSION = "topic_fusion_v1"

sys.path.insert(0, os.path.dirname(__file__))
from business_rules import detect_business

# ---- Semantic (Multi-K8) ----
from semantic_classifier import MODEL_NAME  # noqa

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


# ---- LDA (v2 K11) ----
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
    from collections import defaultdict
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
    return cat, {"prob": float(top_prob), "top2": float(top2_prob), "conf": conf}


def fusion(text):
    # ---- Rule ----
    biz = detect_business(text)
    rule_cat = biz.get("category")
    rule_score = biz.get("score", 0.0)

    # ---- Semantic ----
    sem_scores = _semantic_scores(text)
    order = sorted(sem_scores.items(), key=lambda x: -x[1])
    sem_cat, sem_score = order[0]
    sem_top2, sem_top2_score = order[1]

    # ---- LDA ----
    lda_cat, lda_info = _lda_scores(text)
    lda_eff_score = 0.0
    lda_mapping_conf = "low"
    if lda_cat and lda_info:
        lda_mapping_conf = lda_info["conf"]
        lda_eff_score = lda_info["prob"] * CONF_MAP.get(lda_mapping_conf, 0.4)

    # ---- 强业务规则优先 ----
    if rule_cat and rule_score >= 0.5:
        # rule 高优先：目标类别直接高候选，但结合 semantic
        final_scores = {}
        for cat in LABELS:
            s = 0.0
            s += W_SEMANTIC * sem_scores.get(cat, 0.0)
            s += W_LDA * (lda_eff_score if cat == lda_cat else 0.0)
            s += W_RULE * (rule_score if cat == rule_cat else 0.0)
            final_scores[cat] = s
        order = sorted(final_scores.items(), key=lambda x: -x[1])
        final_cat, final_score = order[0]
        final_top2 = order[1][0]
        final_gap = order[0][1] - order[1][1]
        decision_source = "fusion"
    else:
        # 普通融合
        final_scores = {}
        for cat in LABELS:
            s = 0.0
            s += W_SEMANTIC * sem_scores.get(cat, 0.0)
            s += W_LDA * (lda_eff_score if cat == lda_cat else 0.0)
            s += W_RULE * (rule_score if cat == rule_cat else 0.0)
            final_scores[cat] = s
        order = sorted(final_scores.items(), key=lambda x: -x[1])
        final_cat, final_score = order[0]
        final_top2 = order[1][0]
        final_gap = order[0][1] - order[1][1]
        decision_source = "fusion"

    # ---- uncertain ----
    uncertain = (final_score < UNCERTAIN_FINAL) or (final_gap < UNCERTAIN_GAP)

    return {
        "final_category": final_cat,
        "final_score": round(final_score, 4),
        "top2_category": final_top2,
        "top1_top2_gap": round(final_gap, 4),
        "semantic_category": sem_cat,
        "semantic_score": round(sem_score, 4),
        "lda_category": lda_cat,
        "lda_score": round(lda_info["prob"], 4) if lda_info else 0.0,
        "lda_mapping_confidence": lda_mapping_conf,
        "rule_category": rule_cat,
        "rule_score": rule_score,
        "uncertain": uncertain,
        "decision_source": decision_source,
        "model_version": MODEL_VERSION,
    }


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
        r = fusion(t)
        print(f"\n[{t}]")
        for k in ["final_category","final_score","top2_category","top1_top2_gap",
                  "semantic_category","semantic_score","lda_category","lda_score",
                  "lda_mapping_confidence","rule_category","rule_score","uncertain","decision_source"]:
            print(f"  {k}: {r[k]}")

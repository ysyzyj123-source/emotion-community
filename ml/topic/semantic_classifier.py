"""语义分类器（Sentence-BERT / text2vec + 12 板块 Prototype 余弦相似度，零样本/近零样本）。

输入 text -> sentence embedding -> 与 12 个板块 prototype embedding 算 cosine
输出 top1/top2/gap。

注意：纯语义探针，暂不融合（Fusion Layer 后续单独做）。
"""
import os
import json

BASE = os.path.join(os.path.dirname(__file__), "..")
MODEL_NAME = "shibing624/text2vec-base-chinese"
PROTOTYPE_EMB_PATH = os.path.join(BASE, "data", "models", "semantic", "prototype_embeddings_v1.npy")
PROTOTYPE_META_PATH = os.path.join(BASE, "data", "models", "semantic", "prototype_meta_v1.json")

# 12 板块 Prototype 语义描述（prototype_v1：baseline，已回退）
PROTOTYPE_VERSION = "v1"

PROTOTYPES = {
    "学业": "与课程、考试、复习、论文、挂科、绩点、考研、选课、作业、课堂、补考、学习压力、成绩焦虑和学习求助相关的校园内容。",
    "恋爱": "与表白、暗恋、喜欢、情侣、对象、分手、异地恋、感情矛盾、暧昧、失恋和恋爱困扰相关的内容。",
    "求职": "与实习、就业、招聘、简历、面试、笔试、秋招、春招、offer、HR、工作选择和职业发展相关的内容。",
    "游戏": "与电子游戏、手游、网游、电竞、排位、副本、组队、队友、上分、账号和游戏体验相关的内容。",
    "家庭": "与父母、家人、兄弟姐妹、亲属、家庭关系、家庭矛盾、家庭压力和家庭沟通相关的内容。",
    "心理": "与焦虑、压抑、孤独、内耗、情绪低落、崩溃、失眠、绝望、心理压力和情绪困扰相关的内容。",
    "求助": "以寻求帮助、建议、经验、指导、解答或解决办法为主要目的的帖子，包括'怎么办''求助''请教''帮帮我'等表达。",
    "找搭子": "寻找一起学习、运动、游戏、吃饭、旅行、看电影、参加活动或其他结伴对象的内容，包括找搭子、约伴、结伴等表达。",
    "失物招领": "与丢失、遗失、寻找或捡到校园卡、钥匙、手机、书籍、证件、物品等失物和招领信息相关的内容。",
    "市场": "与二手物品出售、求购、转让、闲置、拼单、团购、交易和价格咨询相关的内容。",
    "闲聊": "以日常聊天、吐槽、分享、段子、吃瓜、随口讨论、校园趣事和轻松交流为主，没有明确任务目标的内容。",
    "生活": "与日常校园生活、天气、饮食、作息、出行、住宿、身体小状况以及其他不属于以上明确主题的普通生活内容相关。",
}

_model = None
_proto_emb = None
_proto_names = None


def _get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(os.getenv("TEXT2VEC_MODEL_PATH") or MODEL_NAME)
    return _model


def build_prototypes():
    """编码 12 个板块 prototype，保存 embedding 缓存。"""
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(os.getenv("TEXT2VEC_MODEL_PATH") or MODEL_NAME)
    names = list(PROTOTYPES.keys())
    texts = [PROTOTYPES[n] for n in names]
    embs = model.encode(texts, normalize_embeddings=True)
    os.makedirs(os.path.dirname(PROTOTYPE_EMB_PATH), exist_ok=True)
    import numpy as np
    np.save(PROTOTYPE_EMB_PATH, embs)
    with open(PROTOTYPE_META_PATH, "w", encoding="utf-8") as f:
        json.dump({"names": names, "model": MODEL_NAME, "version": PROTOTYPE_VERSION}, f, ensure_ascii=False, indent=2)
    print(f"已编码 {len(names)} 个 prototype({PROTOTYPE_VERSION}), 保存到 {PROTOTYPE_EMB_PATH}")
    return embs, names


def _load_proto():
    global _proto_emb, _proto_names
    if _proto_emb is None:
        import numpy as np
        if not os.path.exists(PROTOTYPE_EMB_PATH):
            _proto_emb, _proto_names = build_prototypes()
        else:
            _proto_emb = np.load(PROTOTYPE_EMB_PATH)
            with open(PROTOTYPE_META_PATH, encoding="utf-8") as f:
                _proto_names = json.load(f)["names"]
    return _proto_emb, _proto_names


def classify(text):
    """返回 {semantic_primary, semantic_score, semantic_top2, semantic_top2_score, semantic_gap}。"""
    model = _get_model()
    proto, names = _load_proto()
    import numpy as np
    emb = model.encode([text], normalize_embeddings=True)[0]
    sims = np.dot(proto, emb)  # 归一化后点积 = cosine
    order = sims.argsort()[::-1]
    top1, top2 = int(order[0]), int(order[1])
    s1 = float(sims[top1])
    s2 = float(sims[top2])
    return {
        "semantic_primary": names[top1],
        "semantic_score": round(s1, 4),
        "semantic_top2": names[top2],
        "semantic_top2_score": round(s2, 4),
        "semantic_gap": round(s1 - s2, 4),
    }


if __name__ == "__main__":
    build_prototypes()
    tests = [
        "期末挂科了要补考",
        "出一个九成新显示器",
        "学生卡丢了求找回",
        "找搭子一起打球",
        "我最近很抑郁提不起兴趣",
        "今天天气不错，去吃饭",
    ]
    for t in tests:
        print(f"{t} -> {classify(t)}")

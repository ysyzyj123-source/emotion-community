from ..services.community import alias, categories, waiting, support
"""帖子路由：发帖（触发智能流水线）、浏览、详情。"""
import json
from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import jwt_required

from .. import db
from ..models import Post, Category, SentimentResult, TopicResult, WarningRecord, RiskRecheckRecord
from ..services.ml_service import analyze_sentiment, analyze_topic
from ..services.point_service import add_points
from ..utils.auth_util import current_identity
from ..models.user import User

post_bp = Blueprint("post", __name__)


def _ok(data=None, msg="success", code=0, http=200):
    return jsonify({"code": code, "msg": msg, "data": data}), http


def _fail(msg, code=1, http=400):
    return jsonify({"code": code, "msg": msg}), http


def _category_id_by_name(name):
    cat = Category.query.filter_by(name=name,status=1).first()
    return cat.id if cat else None


@post_bp.post("")
@jwt_required()
def create_post():
    """发帖：同步触发情感分析 + 话题分流，高危内容生成预警记录。"""
    role, uid = current_identity()
    if role != "student":
        return _fail("仅学生可发帖", http=403)

    data = request.get_json() or {}
    title = (data.get("title") or "").strip()
    content = (data.get("content") or "").strip()
    # 作者 tag（可多个，如 "#吃瓜 #八楼409"，空格/逗号分隔；单个 tag ≤10 字）
    tags = (data.get("tags") or "").strip()

    if not title or not content:
        return _fail("标题和正文不能为空")
    if len(title) > 50:
        return _fail("标题最长 50 字")

    post_text = f"{title}\n{content}"
    # 正文用于情感评分，风险复核与分流也读取标题。
    senti = analyze_sentiment(content)
    # 情感决策融合：BERT 主判断 + 证据规则交叉验证 + 强冲突触发复核，修正 final_sentiment/final_valence
    try:
        from ..services.sentiment_fusion import sentiment_fusion
        senti = sentiment_fusion(content, senti)
    except Exception:
        pass
    # 风险复核层：BERT=normal 且命中隐晦/边界风险条件 → DeepSeek 二次复核 emergency
    # 覆盖 senti["emergency"] 为 final_emergency（用于存储与预警）
    try:
        from ..services.risk_recheck import apply_risk_recheck
        senti = apply_risk_recheck(post_text, senti)
    except Exception:
        pass
    topic = analyze_topic(post_text)
    if senti.get("emergency") == "紧急" and senti.get("decision_source") == "current_crisis":
        topic = dict(topic, final_category="心理", decision_source="current_crisis", uncertain=False)
    category_id = _category_id_by_name(topic.get("final_category") or topic.get("category", "生活"))
    if category_id is None:
        category_id = _category_id_by_name("生活")
        topic = dict(topic,final_category="生活")
    if category_id is None:
        return _fail("板块数据未初始化，请先执行 database/init_data.sql", http=503)

    post = Post(
        category_id=category_id,
        user_id=uid,
        title=title,
        content=content,
        tags=tags or None,
        sentiment_label=senti.get("final_sentiment") or senti.get("sentiment"),
        sentiment_conf=senti.get("sentiment_confidence"),
        emergency=senti.get("emergency"),
        emergency_level={"正常": 0, "关注": 1, "紧急": 2}.get(senti.get("emergency")),
        emergency_conf=senti.get("emergency_confidence"),
        category_label=topic.get("final_category") or topic.get("topic_label"),
        model_version=senti.get("model_version"),
        risk_keyword_hit=bool(senti.get("risk_keyword_hit", False)),
        emotion_value=senti.get("final_valence", senti.get("valence", 0.0)) * 10.0 if senti.get("final_valence") is not None else senti.get("valence", 0.0),  # 融合后情感值(-10~+10)
    )
    db.session.add(post)
    db.session.flush()  # 获取 post.id

    # 写入情感分析结果
    db.session.add(SentimentResult(
        target_id=post.id, target_type="post",
        sentiment=senti.get("final_sentiment") or senti.get("sentiment"),
        emergency=senti.get("emergency"),
        score=senti.get("score", 0.0),
        valence=post.emotion_value,  # 持久化统一为 -10~+10；Fusion 内部使用 -1~+1
    ))
    # 写入话题分析结果（Fusion 完整字段）
    db.session.add(TopicResult(
        post_id=post.id,
        topic_label=topic.get("final_category") or topic.get("category"),
        category_id=category_id,
        final_score=topic.get("final_score"),
        semantic_category=topic.get("semantic_category"),
        lda_category=topic.get("lda_category"),
        rule_category=topic.get("rule_category"),
        uncertain=bool(topic.get("uncertain", False)),
        decision_source=topic.get("decision_source"),
        model_version=topic.get("model_version"),
    ))

    # 风险复核审计记录（Risk Recheck 层：教师端可解释"为什么被预警"）
    db.session.add(RiskRecheckRecord(
        post_id=post.id,
        bert_emergency=senti.get("bert_emergency"),
        bert_emergency_confidence=senti.get("bert_emergency_confidence"),
        risk_rule_hit=bool(senti.get("risk_rule_hit", False)),
        risk_recheck_triggered=bool(senti.get("risk_recheck_triggered", False)),
        risk_recheck_result=senti.get("risk_recheck_result"),
        risk_recheck_confidence=senti.get("risk_recheck_confidence"),
        final_emergency=senti.get("final_emergency", senti.get("emergency")),
        decision_source=senti.get("decision_source"),
        reason=senti.get("reason"),
        llm_evidence=json.dumps(senti.get("llm_evidence"), ensure_ascii=False) if senti.get("llm_evidence") else None,
    ))

    from ..services.review import queue_review
    warning_created = queue_review(post.id, post_text, senti)

    # 发帖积分：发布者 +5
    gained = add_points(uid, "post", f"发布帖子 #{post.id}")

    db.session.commit()

    # 初始化动态社区情感状态（原帖初始情感）
    try:
        from ..services.dynamic_sentiment import update_post_dynamic_sentiment
        update_post_dynamic_sentiment(post.id)
    except Exception:
        pass

    # 新帖发布 → 异步重建搜索索引（不阻塞发帖；失败静默）
    try:
        import threading
        from ..services.ml_service import reindex_search_async
        url = current_app.config.get("ML_SEARCH_REINDEX_URL")
        threading.Thread(target=reindex_search_async, args=(url,), daemon=True).start()
    except Exception:
        pass

    return _ok({
        "post_id": post.id,
        "sentiment": post.sentiment_label,
        "emergency": post.emergency,
        "category": topic.get("final_category") or topic.get("category"),
        "topic_label": topic.get("final_category") or topic.get("topic_label"),
        "secondary_candidates": topic.get("secondary_candidates", []),
        "intent_hints": topic.get("intent_hints", []),
        "tags": post.tags,
        "emotion_value": round(post.emotion_value, 2) if post.emotion_value is not None else 0.0,
        "warning": warning_created,
        "points_gained": gained,
    }, "发布成功", http=201)


@post_bp.get("/list")
@jwt_required()
def list_posts():
    """帖子列表（按板块过滤 + 分页）。"""
    category_id = request.args.get("category_id", type=int)
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 10, type=int)
    per_page = min(per_page, 50)

    query = Post.query.filter(Post.status == 1)
    if request.args.get("waiting")=="1":
        query = waiting(query)
    if category_id:
        query = query.filter(Post.category_id == category_id)
    query = query.order_by(Post.create_time.desc(),Post.id.desc())

    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    counts = support(pagination.items)
    items = [{
        **counts.get(p.id, dict(responses=0, supporters=0)),
        "post_id": p.id,
        "title": p.title,
        "content": p.content[:80],  # 列表只展示摘要
        "category_id": p.category_id,
        "sentiment": p.sentiment_label,
        "emergency": p.emergency,
        "tags": p.tags,
        "emotion_value": round(p.emotion_value, 2) if p.emotion_value is not None else 0.0,
        "create_time": p.create_time.strftime("%Y-%m-%d %H:%M") if p.create_time else None,
    } for p in pagination.items]

    return _ok({
        "items": items,
        "page": page,
        "total": pagination.total,
        "pages": pagination.pages,
    })


@post_bp.get("/search")
@jwt_required()
def search_posts():
    """搜索帖子：优先匹配 tag → 标题 → 正文。
    返回结构：{ items: [ {post_id,title,tags,content摘要,category,matched_on} ...] }
    """
    q = (request.args.get("q") or "").strip().lower()
    if not q:
        return _fail("请输入搜索关键词")

    from sqlalchemy import or_, func
    if len(q)>100:
        return _fail("关键词最长 100 字")
    posts = Post.query.filter(Post.status==1,or_(*(
        func.lower(col).contains(q,autoescape=True) for col in (Post.title,Post.tags,Post.content)
    ))).order_by(Post.create_time.desc(),Post.id.desc()).all()
    tag_hits, title_hits, content_hits = [], [], []
    for p in posts:
        tags = (p.tags or "").lower()
        title = (p.title or "").lower()
        content = (p.content or "").lower()
        if q in tags:
            tag_hits.append(p)
        elif q in title:
            title_hits.append(p)
        elif q in content:
            content_hits.append(p)

    from ..models.user import User
    def _item(p, matched_on):
        return {
            "post_id": p.id,
            "title": p.title,
            "tags": p.tags,
            "content": p.content[:80],
            "category": p.category_label,
            "author_nickname": alias(p.id, p.user_id),
            "create_time": p.create_time.strftime("%Y-%m-%d %H:%M") if p.create_time else None,
            "matched_on": matched_on,  # tag/title/content
        }

    items = ([_item(p, "tag") for p in tag_hits] +
             [_item(p, "title") for p in title_hits] +
             [_item(p, "content") for p in content_hits])
    return _ok({"items": items, "total": len(items)})


@post_bp.get("/<int:post_id>")
@jwt_required()
def get_post(post_id):
    """帖子详情（含情感标签、话题、预警状态）。"""
    post = Post.query.get(post_id)
    if not post or post.status != 1:
        return _fail("帖子不存在或已下架", http=404)

    senti = SentimentResult.query.filter_by(
        target_id=post.id, target_type="post").first()
    topi = TopicResult.query.filter_by(post_id=post.id).first()
    warning = WarningRecord.query.filter_by(post_id=post.id, reply_id=None, review_reason=None).first()

    from ..models import Collect
    role, uid = current_identity()
    return _ok({
        "is_mine": role == "student" and post.user_id == uid,
        "collected": role == "student" and Collect.query.filter_by(post_id=post_id,user_id=uid).first() is not None,
        "post_id": post.id,
        "title": post.title,
        "content": post.content,
        "category_id": post.category_id,
        "category": Category.query.get(post.category_id).name if post.category_id else None,
        "author_nickname": alias(post.id, post.user_id),
        "sentiment": post.sentiment_label,
        "emergency": post.emergency,
        "topic_label": topi.topic_label if topi else None,
        "tags": post.tags,
        "emotion_value": round(post.emotion_value, 2) if post.emotion_value is not None else 0.0,
        # 动态社区情感（原帖初始 + 评论加权 + 变化趋势）
        "dynamic_sentiment": _dynamic_sentiment(post.id),
        "is_warning": role=="teacher" and warning is not None,
        "warning_emergency": warning.emergency if role=="teacher" and warning else None,
        "create_time": post.create_time.strftime("%Y-%m-%d %H:%M") if post.create_time else None,
    })


def _dynamic_sentiment(post_id):
    """返回帖子的动态情感状态（无则初始=当前）。"""
    from ..models import PostSentimentState
    state = PostSentimentState.query.filter_by(post_id=post_id).first()
    if state:
        from ..services.dynamic_sentiment import live_discussion, MODEL_VERSION
        mean, current, count = live_discussion(db.session.get(Post, post_id), state.initial_valence)
        delta = current - state.initial_valence
        trend = "improved" if delta >= 0.15 else ("worsened" if delta <= -0.15 else "stable")
        return {
            "initial_valence": state.initial_valence,
            "comment_valence": round(mean, 4),
            "current_valence": round(current, 4),
            "comment_count": count,
            "delta": round(delta, 4),
            "trend": trend,
            "model_version": MODEL_VERSION,
        }
    return None


@post_bp.get("/categories")
@jwt_required()
def list_categories():
    """板块列表。"""
    return _ok(categories())


@post_bp.delete("/<int:post_id>")
@jwt_required()
def withdraw(post_id):
    import threading
    from ..services.ml_service import reindex_search_async
    role, uid = current_identity()
    if role != "student":
        return _fail("仅作者可删除", http=403)
    post = Post.query.filter_by(id=post_id,user_id=uid,status=1).with_for_update().first()
    if not post:
        return _fail("帖子不存在或无权删除", http=404)
    post.status = 2
    db.session.commit()
    threading.Thread(target=reindex_search_async,
                     args=(current_app.config.get("ML_SEARCH_REINDEX_URL"),),daemon=True).start()
    return _ok()

from ..services.community import author_names, feed_metadata, categories, support_filter, support
"""帖子路由：发帖（触发智能流水线）、浏览、详情。"""
import json
from concurrent.futures import Future
from threading import Thread
from urllib.parse import urlsplit
import requests
from datetime import datetime, timedelta
from ..models import PostFollow, PostReturn
from ..models.incentive import Inbox
from ..utils.time_util import format_beijing
from flask import Blueprint, request, jsonify, current_app, send_file
from io import BytesIO
from flask_jwt_extended import jwt_required

from .. import db
from ..models import Post, Category, SentimentResult, TopicResult, WarningRecord, RiskRecheckRecord
from ..services.ml_service import analyze_sentiment, analyze_topic
from ..services.rewards import appearance_for
from ..utils.auth_util import current_identity
from ..models.user import User
from ..models.media import CommunityMedia
from ..models import Reply
from ..models import PostSupport
from ..services.mutual_support import INTENTS, SEEKING, MOODS, metadata as support_metadata
from ..services.taxonomy import route_topic, display_label
from ..services.community_media import prepare_media, save_media, media_map, media_summary, post_media_map

post_bp = Blueprint("post", __name__)


def _ok(data=None, msg="success", code=0, http=200):
    return jsonify({"code": code, "msg": msg, "data": data}), http


def _fail(msg, code=1, http=400):
    return jsonify({"code": code, "msg": msg}), http


def _category_id_by_name(name):
    cat = Category.query.filter_by(name=name,status=1).first()
    return cat.id if cat else None


@post_bp.post("/warm/<action>")
@jwt_required()
def warm_models(action):
    role, _ = current_identity()
    targets = {"publish": ("SENTIMENT", "TOPIC"), "reply": ("REPLY", "SEARCH"), "search": ("SEARCH",)}
    if action not in targets or role not in ("student", "teacher") or (action == "publish" and role != "student"):
        return _fail("无效操作", http=403)
    with requests.Session() as client:
        client.trust_env = False
        for key in targets[action]:
            url = urlsplit(current_app.config.get("ML_" + key + "_URL") or "")
            if url.scheme != "http" or url.hostname not in ("127.0.0.1", "localhost"):
                continue
            try:
                client.post(f"http://127.0.0.1:{url.port}/internal/warm",
                            timeout=0.5, allow_redirects=False)
            except requests.RequestException:
                pass  # Ordinary inference still loads a cold worker.
    return _ok(http=202)


def _topic_async(text):
    app = current_app._get_current_object()
    result = Future()

    def run():
        try:
            with app.app_context():
                value = analyze_topic(text)
            result.set_result(value)
        except Exception as exc:
            result.set_exception(exc)

    Thread(target=run, daemon=True).start()
    return result


def _can_read(post, role, uid):
    return post and (post.status == 1 or
                     (post.status == Post.PRIVATE and role == "student" and post.user_id == uid))


def _refresh_search():
    import threading
    from ..services.ml_service import reindex_search_async
    threading.Thread(target=reindex_search_async,
           args=(current_app.config.get("ML_SEARCH_REINDEX_URL"),), daemon=True).start()


@post_bp.post("")
@jwt_required()
def create_post():
    return _save_post()


@post_bp.patch("/<int:post_id>")
@jwt_required()
def edit_post(post_id):
    return _save_post(post_id)


def _save_post(post_id=None):
    """发帖：同步触发情感分析 + 话题分流，高危内容生成预警记录。"""
    role, uid = current_identity()
    if role != "student":
        return _fail("仅学生可发帖", http=403)

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _fail("请求体必须是 JSON 对象")
    post = None
    if post_id is not None:
        post = Post.query.filter_by(id=post_id, user_id=uid).filter(
            Post.status.in_((1, Post.PRIVATE))).with_for_update().first()
        if not post:
            return _fail("帖子不存在或无权编辑", http=404)
    was_public = bool(post and post.status == 1)
    private = data.get("is_private", bool(post and post.status == Post.PRIVATE))
    if type(private) is not bool:
        return _fail("可见范围无效")
    title = data.get("title", post.title if post else None)
    content = data.get("content", post.content if post else None)
    tags = data.get("tags", post.tags if post else None)
    if not isinstance(title, str) or not isinstance(content, str) or (tags is not None and not isinstance(tags, str)):
        return _fail("标题、正文和标签必须是文本")
    title, content, tags = title.strip(), content.strip(), (tags or "").strip()
    if len(tags) > 255:
        return _fail("标签总长度不能超过 255 字")

    if post and "media" in data:
        return _fail("编辑帖子时保留原附件")
    has_media = bool(media_map(post.id).get(None)) if post and not content else bool(data.get("media"))
    if not title or (not content and not has_media):
        return _fail("请填写标题，并添加正文或附件")
    if len(title) > 50:
        return _fail("标题最长 50 字")

    info = db.session.get(PostSupport, post.id) if post else None
    seeking = data.get("seeking_support", bool(post and post.seeking_support))
    intent = data.get("support_intent", info.intent if info else None)
    if intent is not None and (not isinstance(intent, str) or intent not in INTENTS):
        return _fail('互助需求无效')
    if data.get("support_intent") is not None:
        seeking = intent in SEEKING
    elif post and "seeking_support" not in data:
        seeking = post.seeking_support
    if not isinstance(seeking, bool) and not (post and seeking is None and "seeking_support" not in data):
        return _fail("求助状态无效")
    try:
        media = prepare_media(data.get('media'))
    except ValueError as exc:
        return _fail(str(exc))
    if private:
        if not post:
            category_id = _category_id_by_name("生活")
            if category_id is None:
                return _fail("生活板块未初始化", http=503)
            post = Post(category_id=category_id, user_id=uid)
            db.session.add(post)
        post.status = Post.PRIVATE
        post.title, post.content, post.tags = title, content, tags or None
        post.seeking_support = seeking if post_id is not None else (seeking or None)
        db.session.flush()
        if intent and not info:
            db.session.add(PostSupport(post_id=post.id, intent=intent))
        save_media(media, post.id)
        db.session.commit()
        if was_public:
            _refresh_search()
        return _ok({"post_id": post.id, "is_private": True}, "已保存为私密", http=200 if post_id is not None else 201)

    if was_public and (title, content, tags or None, seeking, intent) == (
        post.title, post.content, post.tags, post.seeking_support, info.intent if info else None
    ):
        return _ok({"post_id": post.id, "is_private": False}, "已保存")

    post_text = f"{title}\n{content}"
    # 正文用于情感评分，风险复核与分流也读取标题。
    pending_topic = _topic_async(post_text)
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
    topic = pending_topic.result()
    if senti.get("emergency") == "紧急" and senti.get("decision_source") == "current_crisis":
        topic = dict(topic, final_category="心理", decision_source="current_crisis", uncertain=False)
    internal = route_topic(post_text, topic.get('final_category') or topic.get('category', '生活'), intent, senti.get('emergency'))
    topic = dict(topic, final_category=internal)
    category_id = _category_id_by_name(internal)
    if category_id is None:
        category_id = _category_id_by_name("生活")
        topic = dict(topic,final_category="生活")
    if category_id is None:
        return _fail("板块数据未初始化，请先执行 database/init_data.sql", http=503)

    fields = dict(
        status=1,
        category_id=category_id,
        user_id=uid,
        title=title,
        content=content,
        tags=tags or None,
        seeking_support=seeking if post_id is not None else (seeking or None),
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
    if post:
        for key, value in fields.items():
            setattr(post, key, value)
        SentimentResult.query.filter_by(target_id=post.id, target_type="post").delete()
        TopicResult.query.filter_by(post_id=post.id).delete()
        RiskRecheckRecord.query.filter_by(post_id=post.id).delete()
    else:
        post = Post(**fields)
        db.session.add(post)
    db.session.flush()
    if info:
        info.intent = intent
    elif intent:
        db.session.add(PostSupport(post_id=post.id, intent=intent))
    save_media(media, post.id)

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
    warning_created = queue_review(post.id, post_text, senti, reuse_pending=post_id is not None)
    from ..services.evolution import snapshot
    snapshot(post)

    # 发帖积分：发布者 +5
    # 发布积分在首次收到他人的有效回复时结算。

    db.session.commit()

    # 初始化动态社区情感状态（原帖初始情感）
    try:
        from ..services.dynamic_sentiment import update_post_dynamic_sentiment
        update_post_dynamic_sentiment(post.id)
    except Exception:
        pass

    _refresh_search()

    return _ok({
        "post_id": post.id,
        "media_summary": media_summary(media),
        "sentiment": post.sentiment_label,
        "emergency": post.emergency,
        "category": display_label(topic.get("final_category") or topic.get("category")),
        "topic_label": display_label(topic.get("final_category") or topic.get("topic_label")),
        "secondary_candidates": topic.get("secondary_candidates", []),
        "intent_hints": topic.get("intent_hints", []),
        "tags": post.tags,
        "emotion_value": round(post.emotion_value, 2) if post.emotion_value is not None else 0.0,
        "warning": warning_created,
        "points_gained": 0,
    }, "已保存" if post_id is not None else "发布成功", http=200 if post_id is not None else 201)


@post_bp.get("/list")
@jwt_required()
def list_posts():
    """帖子列表（按板块过滤 + 分页）。"""
    category_id = request.args.get("category_id", type=int)
    page = max(1, request.args.get("page", 1, type=int))
    per_page = max(1, min(request.args.get("per_page", 10, type=int), 50))

    query = Post.query.filter(Post.status == 1)
    mode = request.args.get("support") or ("legacy_waiting" if request.args.get("waiting") == "1" else None)
    query = support_filter(query, mode)
    if category_id:
        query = query.filter(Post.category_id == category_id)
    if mode == "waiting":
        query = query.order_by(Post.create_time.asc(), Post.id.asc())
    elif mode == "seeking":
        query = query.order_by(db.func.coalesce(Post.progress_at, Post.create_time).desc(), Post.id.desc())
    else:
        query = query.order_by(Post.create_time.desc(), Post.id.desc())

    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    meta = feed_metadata(pagination.items)
    counts = support(pagination.items)
    details = support_metadata(pagination.items, counts)
    attachments = post_media_map([p.id for p in pagination.items])
    items = [{
        **meta[p.id],
        **counts.get(p.id, dict(responses=0, supporters=0)),
        **details[p.id],
        "post_id": p.id,
        "title": p.title,
        "content": p.content[:160], "truncated": len(p.content)>160,  # 列表只展示摘要
        "media": attachments.get(p.id, []),
        "seeking_support": p.seeking_support,
        "category_id": p.category_id,
        "sentiment": p.sentiment_label,
        "emergency": p.emergency,
        "tags": p.tags,
        "emotion_value": round(p.emotion_value, 2) if p.emotion_value is not None else 0.0,
        "create_time": format_beijing(p.create_time),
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
    names = author_names(p.user_id for p in posts)
    appearances = appearance_for({p.user_id for p in posts})
    def _item(p, matched_on):
        return {
            "post_id": p.id,
            "title": p.title,
            "tags": p.tags,
            "content": p.content[:80],
            "category": display_label(p.category_label),
            "author_nickname": names.get(p.user_id, "已注销用户"),
            "appearance": appearances.get(p.user_id, {}),
            "create_time": format_beijing(p.create_time),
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
    role, uid = current_identity()
    if not _can_read(post, role, uid):
        return _fail("帖子不存在或已下架", http=404)
    if post.status == Post.PRIVATE:
        response, status = _ok(dict(post_id=post.id, title=post.title, content=post.content,
                                    tags=post.tags, is_mine=True, is_private=True,
                                    create_time=format_beijing(post.create_time),
                                    media=media_map(post.id).get(None, [])))
        response.headers["Cache-Control"] = "private, no-store"
        return response, status

    senti = SentimentResult.query.filter_by(
        target_id=post.id, target_type="post").first()
    topi = TopicResult.query.filter_by(post_id=post.id).first()
    warning = WarningRecord.query.filter_by(post_id=post.id, reply_id=None, review_reason=None).first()

    from ..models import Collect
    role, uid = current_identity()
    return _ok({
        **support_metadata([post], support([post]), uid if role == 'student' else None)[post.id],
        "is_mine": role == "student" and post.user_id == uid,
        "seeking_support": post.seeking_support,
        "progress_text": post.progress_text,
        "progress_at": post.progress_at.isoformat() + "Z" if post.progress_at else None,
        "following": role == "student" and db.session.get(PostFollow, (post_id, uid)) is not None,
        "collected": role == "student" and Collect.query.filter_by(post_id=post_id,user_id=uid).first() is not None,
        "post_id": post.id,
        "title": post.title,
        "content": post.content,
        "media": media_map(post.id).get(None, []),
        "category_id": post.category_id,
        "category": display_label(Category.query.get(post.category_id).name) if post.category_id else None,
        "author_nickname": author_names([post.user_id]).get(post.user_id, "已注销用户"),
        "appearance": appearance_for([post.user_id]).get(post.user_id, {}),
        "sentiment": post.sentiment_label,
        "emergency": post.emergency,
        "topic_label": display_label(topi.topic_label) if topi else None,
        "tags": post.tags,
        "emotion_value": round(post.emotion_value, 2) if post.emotion_value is not None else 0.0,
        # 动态社区情感（原帖初始 + 评论加权 + 变化趋势）
        "dynamic_sentiment": _dynamic_sentiment(post.id),
        "is_warning": role=="teacher" and warning is not None,
        "warning_emergency": warning.emergency if role=="teacher" and warning else None,
        "create_time": format_beijing(post.create_time),
    })


@post_bp.get('/media/<media_id>')
@jwt_required()
def get_community_media(media_id):
    media = db.session.get(CommunityMedia, media_id)
    if not media or media.status != 'approved' or not media.payload:
        return _fail('附件不存在或不可查看', http=404)
    post = db.session.get(Post, media.post_id)
    if not _can_read(post, *current_identity()):
        return _fail('附件不存在或不可查看', http=404)
    if media.reply_id is not None:
        reply = db.session.get(Reply, media.reply_id)
        if not reply or reply.hidden or reply.post_id != post.id:
            return _fail('附件不存在或不可查看', http=404)
    response = send_file(BytesIO(media.payload), mimetype=media.mime, download_name=media.id, max_age=0)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Cache-Control'] = 'private, no-store'
    return response


@post_bp.put("/<int:post_id>/progress")
@jwt_required()
def save_progress(post_id):
    role, uid = current_identity()
    if role != "student":
        return _fail("仅楼主可更新进展", http=403)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not ({"text", "seeking_support"} & data.keys()):
        return _fail("请填写进展或更新求助状态")
    text = data.get("text")
    if "text" in data and (not isinstance(text, str) or len(text.strip()) > 200):
        return _fail("进展最多 200 字")
    if "seeking_support" in data and not isinstance(data["seeking_support"], bool):
        return _fail("求助状态无效")
    from ..services.evolution import similarity, record, snapshot, EmotionEvent
    preview = db.session.get(Post,post_id)
    if not preview or preview.status!=1:
        return _fail("帖子不可用", http=404)
    if preview.user_id!=uid:
        return _fail("仅楼主可更新进展", http=403)
    if text and text.strip():
        pair = similarity(preview,text.strip())
        analysis = analyze_sentiment(text.strip()) or {}
    post = Post.query.filter_by(id=post_id,status=1,user_id=uid).populate_existing().with_for_update().first()
    if not post:
        return _fail("帖子不可用", http=404)
    now = datetime.utcnow()
    if "seeking_support" in data:
        post.seeking_support = data["seeking_support"]
    if "text" in data and (text.strip() or None) != post.progress_text:
        post.progress_text = text.strip() or None
        post.progress_at = now
        if not post.progress_text:
            EmotionEvent.query.filter_by(post_id=post_id,kind='progress').delete()
        else:
            record(post,post.progress_text,pair,analysis=analysis)
        state = snapshot(post)
        if post.progress_text:
            from ..services.review import review_discussion
            review_discussion(post, state, now)
            recent = {uid for uid, in db.session.query(Inbox.user_id).filter_by(
                post_id=post_id, kind="progress"
            ).filter(Inbox.created >= now - timedelta(minutes=15)).with_for_update()}
            followers = PostFollow.query.filter_by(post_id=post_id).filter(
                PostFollow.user_id.notin_(recent)
            ).with_for_update()
            db.session.add_all(
                Inbox(post_id=post_id, user_id=row.user_id, kind="progress", content="你关注的帖子有新进展")
                for row in followers
            )
    db.session.commit()
    return _ok({"seeking_support": post.seeking_support, "progress_text": post.progress_text})


@post_bp.put('/<int:post_id>/checkin')
@jwt_required()
def checkin(post_id):
    role, uid = current_identity()
    if role != 'student':
        return _fail('仅楼主可填写回访', http=403)
    post = Post.query.filter_by(id=post_id, status=1, user_id=uid).with_for_update().first()
    if not post:
        return _fail('帖子不可用', http=404)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('mood'), str) or data['mood'] not in MOODS:
        return _fail('请选择当前感受')
    helpful = data.get('helpful')
    if helpful is not None and type(helpful) is not bool:
        return _fail('互助反馈无效')
    info = db.session.get(PostSupport, post_id, with_for_update=True)
    if not info:
        info = PostSupport(post_id=post_id)
        db.session.add(info)
    from ..services.evolution import submit
    try:
        submit(post,info,data,datetime.utcnow())
    except ValueError as exc:
        return _fail(str(exc))
    db.session.commit()
    return _ok({'saved': True})


@post_bp.route("/<int:post_id>/follow", methods=["PUT", "DELETE"])
@jwt_required()
def follow_progress(post_id):
    role, uid = current_identity()
    if role != "student":
        return _fail("仅学生可关注", http=403)
    post = Post.query.filter_by(id=post_id, status=1).with_for_update().first()
    if not post:
        return _fail("帖子不可用", http=404)
    if post.user_id == uid:
        return _fail("楼主无需关注自己的帖子", http=403)
    following = request.method == "PUT"
    row = db.session.get(PostFollow, (post_id, uid), with_for_update=True)
    if following and not row:
        db.session.add(PostFollow(post_id=post_id, user_id=uid))
    if not following and row:
        db.session.delete(row)
    db.session.commit()
    return _ok({"following": following})


@post_bp.put("/<int:post_id>/return")
@jwt_required()
def record_return(post_id):
    role, uid = current_identity()
    if role != "student":
        return _fail("仅楼主可以记录回访", http=403)
    post = Post.query.filter_by(id=post_id, status=1).with_for_update().first()
    if not post or post.user_id != uid:
        return _fail("帖子不可用", http=404)
    now = datetime.utcnow()
    if post.create_time and post.create_time <= now - timedelta(minutes=5) and not db.session.get(PostReturn, post_id, with_for_update=True):
        db.session.add(PostReturn(post_id=post_id, first_at=now))
        db.session.commit()
    return _ok()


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
    role, uid = current_identity()
    if role != "student":
        return _fail("仅作者可删除", http=403)
    post = Post.query.filter_by(id=post_id,user_id=uid).filter(
        Post.status.in_((1, Post.PRIVATE))).with_for_update().first()
    if not post:
        return _fail("帖子不存在或无权删除", http=404)
    post.status = 2
    db.session.commit()
    _refresh_search()
    return _ok()


@post_bp.route("/<int:post_id>/scores", methods=["GET", "PUT"])
@jwt_required()
def review_scores(post_id):
    from ..models import Reply
    from ..services.dynamic_sentiment import update_post_dynamic_sentiment
    from ..services.evolution import EmotionEvent, snapshot
    role, uid = current_identity()
    if role not in ("admin", "teacher"):
        return _fail("无评分权限", http=403)
    query = Post.query.filter_by(id=post_id).filter(Post.status.in_((0, 1) if role=="admin" else (1,)))
    post = query.with_for_update().first() if request.method=="PUT" else query.first()
    if not post:
        return _fail("帖子不可用", http=404)
    replies = Reply.query.filter_by(post_id=post.id)
    if role == "teacher":
        replies = replies.filter(Reply.hidden.isnot(True))
    if request.method == "PUT":
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return _fail("参数错误")
        rid, value = data.get("reply_id"), data.get("value")
        if "reply_id" not in data or (rid is not None and (type(rid) is not int or rid <= 0)):
            return _fail("评分对象无效")
        low, high = (0, 1) if rid else (-10, 10)
        if type(value) not in (int, float) or not low <= value <= high:
            return _fail("分值超出范围")
        target = replies.filter_by(id=rid).with_for_update().first() if rid else post
        if not target:
            return _fail("评论不可用", http=404)
        field = "sunshine" if rid else "emotion_value"
        old = getattr(target, field)
        if "previous" not in data or data["previous"] != old:
            return _fail("分值已变化，请刷新后重评", http=409)
        setattr(target, field, value)
        if not rid:
            SentimentResult.query.filter_by(target_type="post", target_id=post_id).update({"valence":value})
        db.session.add(EmotionEvent(post_id=post_id, kind="score_review", features=dict(
            role=role, reviewer=uid, target=rid, field=field, before=old, after=value)))
        db.session.flush()
        update_post_dynamic_sentiment(post_id, commit=False)
        snapshot(post)
        db.session.commit()
    return _ok(dict(value=post.emotion_value, replies=[
        dict(id=r.id, text=r.content, value=r.sunshine) for r in replies.order_by(Reply.id)]))

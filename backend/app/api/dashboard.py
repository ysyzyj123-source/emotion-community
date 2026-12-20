"""数据看板：情感趋势、话题分布统计。

供心理辅导老师 / 管理员查看全局情绪走向与热点话题。
"""
from datetime import datetime, timedelta

from ..utils.time_util import format_beijing
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from sqlalchemy import func

from .. import db
from ..models import SentimentResult, TopicResult, Post, Reply, User, Category, PostReturn
from ..utils.auth_util import current_identity
from ..services.taxonomy import display_label

dashboard_bp = Blueprint("dashboard", __name__)


def _ok(data=None, msg="success", code=0):
    return jsonify({"code": code, "msg": msg, "data": data}), 200


def _fail(msg, code=1, http=400):
    return jsonify({"code": code, "msg": msg}), http


def _require_viewer():
    """看板允许心理辅导老师或管理员查看。"""
    role, uid = current_identity()
    if role in ("teacher", "admin"):
        return role
    return None


def _sample_query(query):
    sample = request.args.get('sample','all')
    demo = Post.tags.contains('#模拟演示', autoescape=True)
    if sample == 'demo': query = query.filter(demo)
    elif sample == 'real': query = query.filter(Post.tags.is_(None) | ~demo)
    return query


@dashboard_bp.get("/sentiment-trend")
@jwt_required()
def sentiment_trend():
    """情感趋势：每条帖子一个情感点，按发帖时间顺序排列。

    返回最近公开帖子的 {序号, 时间, 情感分值} 及该样本的平均值。
    使用帖子自身的 -10~+10 情感分值，兼容历史分析记录的旧量纲。
    """
    if not _require_viewer():
        return _fail("仅心理辅导老师或管理员可查看", http=403)

    limit = request.args.get("limit", 50, type=int)
    limit = max(1, min(limit, 200))

    rows = (_sample_query(db.session.query(
                SentimentResult.target_id,
                func.coalesce(Post.emotion_value, SentimentResult.valence),
                Post.create_time)
            .join(Post, Post.id == SentimentResult.target_id)
            .filter(SentimentResult.target_type == "post", Post.status == 1))
            .order_by(Post.create_time.desc(), Post.id.desc(), SentimentResult.id.desc())
            .limit(limit)
            .all())
    rows.reverse()

    points = []
    valence_values = []
    for idx, (target_id, valence, create_time) in enumerate(rows, start=1):
        v = valence if valence is not None else 0.0
        valence_values.append(v)
        points.append({
            "index": idx,
            "post_id": target_id,
            "time": format_beijing(create_time),
            "valence": round(v, 2),
        })

    avg_valence = round(sum(valence_values) / len(valence_values), 2) if valence_values else 0.0

    return _ok({
        "points": points,
        "avg": avg_valence,
        "min": -10,
        "max": 10,
    })


@dashboard_bp.get("/topic-distribution")
@jwt_required()
def topic_distribution():
    """话题分布：各板块的帖子数量。"""
    if not _require_viewer():
        return _fail("仅心理辅导老师或管理员可查看", http=403)

    rows = (_sample_query(db.session.query(Post.category_id, func.count().label("cnt"))
            .filter(Post.status == 1))
            .group_by(Post.category_id).all())

    cats = {c.id: display_label(c.name) for c in Category.query.all()}
    labels, values = [], []
    for cat_id, cnt in rows:
        labels.append(cats.get(cat_id, "未知"))
        values.append(cnt)

    return _ok({"labels": labels, "values": values})


@dashboard_bp.get("/post-stats")
@jwt_required()
def post_stats():
    """帖子/回复/用户概览数字。"""
    if not _require_viewer():
        return _fail("仅心理辅导老师或管理员可查看", http=403)

    return _ok({
        "posts": _sample_query(Post.query.filter_by(status=1)).count(),
        "replies": _sample_query(Reply.query.join(Post,Post.id==Reply.post_id).filter(
            Post.status==1,Reply.hidden.isnot(True))).count(),
        "users": User.query.count(),
    })


@dashboard_bp.get("/support-stats")
@jwt_required()
def support_stats():
    if not _require_viewer():
        return _fail("仅心理辅导老师或管理员可查看", http=403)
    now = datetime.utcnow()
    query = Post.query.filter(Post.status == 1, Post.create_time >= now - timedelta(days=7))
    query = _sample_query(query)
    posts = query.all()
    ids = [p.id for p in posts]
    other_first = dict(db.session.query(Reply.post_id, func.min(Reply.create_time)).join(
        Post, Post.id == Reply.post_id).filter(Reply.post_id.in_(ids), Reply.hidden.isnot(True),
        Reply.user_id != Post.user_id).group_by(Reply.post_id))
    author_last = dict(db.session.query(Reply.post_id, func.max(Reply.create_time)).join(
        Post, Post.id == Reply.post_id).filter(Reply.post_id.in_(ids), Reply.hidden.isnot(True),
        Reply.user_id == Post.user_id).group_by(Reply.post_id))
    revisited = {row.post_id for row in PostReturn.query.filter(PostReturn.post_id.in_(ids))}
    mature = [p for p in posts if p.create_time <= now - timedelta(hours=24)]
    promptly = sum(bool(other_first.get(p.id) and other_first[p.id] <= p.create_time + timedelta(hours=24))
                   for p in mature)
    replied = [p for p in posts if other_first.get(p.id)]
    continued = sum(any(moment and moment > other_first[p.id]
                        for moment in (author_last.get(p.id), p.progress_at)) for p in replied)
    returned_authors = {p.user_id for p in posts if p.id in revisited or p.progress_at}
    from ..models import PostSupport
    infos = {i.post_id:i for i in PostSupport.query.filter(PostSupport.post_id.in_(ids))}
    seeking = [p for p in posts if p.seeking_support is True or (p.id in infos and infos[p.id].intent in ('comfort','advice','resonance'))]
    seeking_replied = [p for p in seeking if p.id in other_first]
    seeking_mature = [p for p in seeking if p in mature]
    feedback = [infos[p.id] for p in seeking if p.id in infos and infos[p.id].mood not in (None,'skip')]
    assessed = [i for i in feedback if i.helpful is not None]
    times = [(other_first[p.id]-p.create_time).total_seconds()/3600 for p in seeking_replied]
    return _ok(dict(window_days=7, mature_posts=len(mature), first_reply_within_day=promptly,
                    authors=len({p.user_id for p in posts}), returning_authors=len(returned_authors),
                    replied_posts=len(replied), continued_posts=continued,
                    seeking_posts=len(seeking), seeking_replied=len(seeking_replied), seeking_mature=len(seeking_mature),
                    seeking_prompt=sum(bool(other_first.get(p.id) and other_first[p.id]<=p.create_time+timedelta(days=1)) for p in seeking_mature),
                    average_response_hours=round(sum(times)/len(times),2) if times else None,
                    waiting=sum(p.seeking_support is True and p.id not in other_first for p in seeking),
                    assessed=len(assessed), helped=sum(i.helpful is True for i in assessed),
                    feedback_count=len(feedback), improved=sum(i.mood in ('better','much_better') for i in feedback),
                    sentiment_distribution={label:sum(p.sentiment_label==label for p in posts) for label in ('正向','中性','负向')}))

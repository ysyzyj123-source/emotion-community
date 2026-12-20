import hashlib
import hmac
import json
from flask import current_app
from redis.exceptions import RedisError
from ..models import Category
from .nickname import letter_code


def author_names(ids):
    from ..models import User
    ids = set(ids)
    return dict(User.query.with_entities(User.id, User.nickname).filter(User.id.in_(ids)).all()) if ids else {}


def feed_metadata(posts):
    from ..models import Collect
    from ..utils.auth_util import current_identity
    from .rewards import appearance_for
    ids = {p.user_id for p in posts}
    names = author_names(ids)
    appearances = appearance_for(ids)
    role, uid = current_identity()
    saved = set()
    if posts and role == "student":
        saved = {r.post_id for r in Collect.query.filter(
            Collect.user_id == uid, Collect.post_id.in_([p.id for p in posts])).all()}
    return {p.id: dict(author_nickname=names.get(p.user_id, "已注销用户"),
                       appearance=appearances.get(p.user_id, {}), collected=p.id in saved) for p in posts}


def scoped_alias(scope, object_id, uid):
    key = current_app.config["JWT_SECRET_KEY"].encode()
    token = hmac.new(key, f"{scope}:{object_id}:{uid}".encode(), hashlib.sha256)
    # Thread-specific pseudonym, stable within a thread and unrelated to login name.
    digest = token.digest()
    words = ("微光", "云朵", "山茶", "清风", "海盐", "星河", "雪花", "月影",
             "晨雨", "竹叶", "森林", "松果", "晚霞", "溪流", "远山", "晴空")
    left = words[digest[0] % len(words)]
    return f"{left}的{letter_code(int.from_bytes(digest[1:9], 'big'))}"


def categories(invalidate=False):
    from .taxonomy import display_label, DESCRIPTIONS
    cache = current_app.redis
    key = "empathia:categories:v3:" + hashlib.sha256(
        str(current_app.config["SQLALCHEMY_DATABASE_URI"]).encode()).hexdigest()
    try:
        if invalidate:
            if current_app.testing:
                return
            cache.delete(key)
            return
        if not current_app.testing:
            data = cache.get(key)
            if data:
                return json.loads(data)
    except (RedisError, ValueError):
        if invalidate:
            return
    rows = [{"id": c.id, "name": display_label(c.name), "description": DESCRIPTIONS.get(c.name, c.description)}
            for c in Category.query.filter_by(status=1).order_by(Category.sort, Category.id)]
    if not current_app.testing:
        try:
            cache.setex(key, 60, json.dumps(rows))
        except RedisError:
            pass
    return rows


def support_filter(query, mode):
    from ..models import Post, Reply, WarningRecord, PostSupport
    reply = Reply.query.filter(Reply.post_id == Post.id, Reply.user_id != Post.user_id,
                              Reply.hidden.isnot(True)).exists()
    alert = WarningRecord.query.filter(WarningRecord.post_id == Post.id,
                                      WarningRecord.status.in_(("pending", "following")),
                                      WarningRecord.emergency == "紧急").exists()
    if mode in ("waiting", "legacy_waiting"):
        seeking = Post.seeking_support.is_(True) if mode == "waiting" else Post.seeking_support.isnot(False)
        return query.filter(seeking, ~reply, ~alert, Post.emergency.is_distinct_from("紧急"))
    if mode == "seeking":
        return query.filter(Post.seeking_support.is_(True), reply, ~alert, Post.emergency.is_distinct_from("紧急"))
    if mode == 'recovery':
        confirmed = PostSupport.query.filter(PostSupport.post_id == Post.id, PostSupport.helpful.is_(True), Post.seeking_support.is_(False)).exists()
        from sqlalchemy import or_
        from .taxonomy import RECOVERY_PHRASES
        shared = or_(*(column.contains(phrase,autoescape=True) for column in (Post.title,Post.content) for phrase in RECOVERY_PHRASES))
        return query.filter((confirmed | shared), ~alert, Post.emergency.is_distinct_from('紧急'))
    return query


def support(posts):
    from .. import db
    from ..models import Post, Reply
    if not posts:
        return {}
    rows = db.session.query(Reply.post_id, db.func.count(Reply.id),
                            db.func.count(db.distinct(Reply.user_id))).join(
        Post,Post.id==Reply.post_id).filter(Reply.post_id.in_([p.id for p in posts]),
        Reply.user_id!=Post.user_id, Reply.hidden.isnot(True)).group_by(Reply.post_id)
    return {pid:dict(responses=count, supporters=people) for pid,count,people in rows}

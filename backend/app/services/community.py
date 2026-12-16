import hashlib
import hmac
import json
from flask import current_app
from redis.exceptions import RedisError
from ..models import Category


def alias(post_id, uid):
    key = current_app.config["JWT_SECRET_KEY"].encode()
    token = hmac.new(key, f"thread:{post_id}:{uid}".encode(), hashlib.sha256)
    return "同学·" + token.hexdigest()[:8]


def categories(invalidate=False):
    cache = current_app.redis
    key = "empathia:categories:" + hashlib.sha256(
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
    rows = [{"id": c.id, "name": c.name, "description": c.description}
            for c in Category.query.filter_by(status=1).order_by(Category.sort, Category.id)]
    if not current_app.testing:
        try:
            cache.setex(key, 60, json.dumps(rows))
        except RedisError:
            pass
    return rows


def waiting(query):
    from ..models import Post, Reply
    response = Reply.query.filter(Reply.post_id==Post.id, Reply.user_id!=Post.user_id,
                                  Reply.hidden.isnot(True)).exists()
    return query.filter(~response)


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

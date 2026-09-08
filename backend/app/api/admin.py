"""管理员路由：用户状态、帖子上下架、积分规则与系统统计。"""
import threading

from flask import Blueprint, jsonify, request, current_app
from flask_jwt_extended import jwt_required
from sqlalchemy import or_

from .. import db
from ..models import User, Post, Category, WarningRecord, Report, Feedback
from ..services.ml_service import reindex_search_async
from ..services.point_service import RULES, LEVEL_STEP
from ..utils.auth_util import current_identity

admin_bp = Blueprint("admin", __name__)


@admin_bp.before_request
@jwt_required()
def require_admin():
    role, _ = current_identity()
    if role != "admin":
        return jsonify({"code": 1, "msg": "仅管理员可访问"}), 403


def _ok(data=None, msg="success"):
    return jsonify({"code": 0, "msg": msg, "data": data}), 200


def _fail(msg, http=400):
    return jsonify({"code": 1, "msg": msg}), http


def _pagination():
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    page_size = max(1, min(request.args.get("page_size", 20, type=int) or 20, 100))
    return page, page_size


@admin_bp.get("/users")
def list_users():
    page, page_size = _pagination()
    keyword = (request.args.get("keyword") or "").strip()
    status = request.args.get("status", type=int)
    query = User.query
    if keyword:
        query = query.filter(or_(User.nickname.contains(keyword), User.student_no.contains(keyword)))
    if status in (0, 1):
        query = query.filter(User.status == status)
    total = query.count()
    users = query.order_by(User.create_time.desc(), User.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return _ok({"items": [{
        "id": user.id,
        "student_no": user.student_no,
        "nickname": user.nickname,
        "points": user.points or 0,
        "level": user.level or 1,
        "status": user.status,
        "create_time": user.create_time.strftime("%Y-%m-%d %H:%M") if user.create_time else None,
    } for user in users], "total": total, "page": page, "page_size": page_size})


@admin_bp.put("/users/<int:user_id>/status")
def update_user_status(user_id):
    status = (request.get_json() or {}).get("status")
    if status not in (0, 1):
        return _fail("status 只能为 0 或 1")
    user = db.session.get(User, user_id)
    if not user:
        return _fail("用户不存在", 404)
    user.status = status
    db.session.commit()
    return _ok({"user_id": user.id, "status": user.status}, "用户状态已更新")


@admin_bp.get("/posts/audit")
def audit_posts():
    page, page_size = _pagination()
    keyword = (request.args.get("keyword") or "").strip()
    status = request.args.get("status", type=int)
    query = Post.query
    if keyword:
        query = query.filter(or_(Post.title.contains(keyword), Post.content.contains(keyword)))
    if status in (0, 1):
        query = query.filter(Post.status == status)
    total = query.count()
    posts = query.order_by(Post.create_time.desc(), Post.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    user_ids = {post.user_id for post in posts}
    category_ids = {post.category_id for post in posts}
    users = {user.id: user.nickname for user in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}
    categories = {cat.id: cat.name for cat in Category.query.filter(Category.id.in_(category_ids)).all()} if category_ids else {}
    return _ok({"items": [{
        "id": post.id,
        "title": post.title,
        "content": post.content[:120],
        "author": users.get(post.user_id, "未知"),
        "category": categories.get(post.category_id, post.category_label or "未知"),
        "sentiment": post.sentiment_label,
        "emergency": post.emergency,
        "status": post.status,
        "create_time": post.create_time.strftime("%Y-%m-%d %H:%M") if post.create_time else None,
    } for post in posts], "total": total, "page": page, "page_size": page_size})


@admin_bp.put("/posts/<int:post_id>/status")
def update_post_status(post_id):
    status = (request.get_json() or {}).get("status")
    if status not in (0, 1):
        return _fail("status 只能为 0 或 1")
    post = db.session.get(Post, post_id)
    if not post:
        return _fail("帖子不存在", 404)
    post.status = status
    db.session.commit()
    url = current_app.config.get("ML_SEARCH_REINDEX_URL")
    threading.Thread(target=reindex_search_async, args=(url,), daemon=True).start()
    return _ok({"post_id": post.id, "status": post.status}, "帖子状态已更新")


@admin_bp.get("/config/points")
def get_points_config():
    labels = {
        "post": "发布帖子", "reply": "有效回复", "adopted": "回复被采纳",
        "reply_liked": "回复获赞", "post_replied": "帖子收到回复",
    }
    return _ok({"rules": [{"action": key, "label": labels[key], "points": value}
                           for key, value in RULES.items()], "level_step": LEVEL_STEP,
                "editable": False})


@admin_bp.get("/stats/board")
def stats_board():
    """数据统计看板。"""
    return _ok({
        "users": {"total": User.query.count(), "active": User.query.filter_by(status=1).count(),
                  "disabled": User.query.filter_by(status=0).count()},
        "posts": {"total": Post.query.count(), "active": Post.query.filter_by(status=1).count(),
                  "hidden": Post.query.filter_by(status=0).count()},
        "warnings": {"total": WarningRecord.query.count(),
                     "pending": WarningRecord.query.filter_by(status="pending").count()},
        "reports_pending": Report.query.filter_by(status=0).count(),
        "feedback_pending": Feedback.query.filter_by(status=0).count(),
    })

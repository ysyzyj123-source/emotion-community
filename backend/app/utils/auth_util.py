"""JWT 鉴权辅助：从 token 解析当前用户身份。"""
from functools import wraps
import hashlib
import hmac

from flask import jsonify, current_app
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request


def admin_session_version(admin):
    """Tie admin sessions to the current password without a schema change."""
    key = current_app.config["JWT_SECRET_KEY"].encode("utf-8")
    return hmac.new(key, f"admin:{admin.id}:{admin.password}".encode("utf-8"), hashlib.sha256).hexdigest()


def teacher_session_version(teacher):
    """Invalidate all teacher sessions after a password change, without a migration."""
    key = current_app.config["JWT_SECRET_KEY"].encode("utf-8")
    return hmac.new(key, f"teacher:{teacher.id}:{teacher.password}".encode("utf-8"), hashlib.sha256).hexdigest()


def current_identity():
    """返回 (role, user_id)。需要请求已带 JWT。"""
    identity = get_jwt_identity()  # 形如 "role:id"
    if not identity:
        return None, None
    role, _, uid = identity.partition(":")
    try:
        return role, int(uid)
    except (ValueError, TypeError):
        return role, None


def login_required(fn):
    """要求登录（任意角色）。"""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        verify_jwt_in_request()
        return fn(*args, **kwargs)
    return wrapper

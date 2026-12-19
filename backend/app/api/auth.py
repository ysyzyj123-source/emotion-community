"""认证路由：注册、登录。

- 注册：仅普通学生（格式化昵称 + 密码），密码哈希存储，昵称唯一。
- 登录：三类角色（student/teacher/admin），按角色查对应表，校验密码，返回 JWT。
"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash, check_password_hash

from ..models import User, Teacher, Admin
from ..services.nickname import valid_nickname, NICKNAME_ERROR, ADMIN_NICKNAME
from ..utils.auth_util import admin_session_version, teacher_session_version
from .. import db

auth_bp = Blueprint("auth", __name__)

# 角色 -> (对应模型, 登录主键字段, 显示名字段)
ROLE_MAP = {
    "student": (User, User.nickname, User.nickname),
    "teacher": (Teacher, Teacher.job_no, Teacher.name),
    "admin": (Admin, Admin.username, Admin.username),
}


def _ok(data=None, msg="success", code=0, http=200):
    return jsonify({"code": code, "msg": msg, "data": data}), http


def _fail(msg, code=1, http=400):
    return jsonify({"code": code, "msg": msg}), http


@auth_bp.post("/register")
def register():
    """学生注册：昵称 + 密码。"""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not all(isinstance(data.get(key), str) for key in ("nickname", "password")):
        return _fail("昵称和密码必须是文本")
    nickname, password = data["nickname"], data["password"]

    # 字段校验
    if not nickname or not password:
        return _fail("昵称、密码不能为空")
    if not valid_nickname(nickname):
        return _fail(NICKNAME_ERROR)
    if nickname == ADMIN_NICKNAME:
        return _fail("该昵称已被使用", http=409)
    if len(password) > 128:
        return _fail("密码最长 128 位")

    # 昵称唯一校验
    if User.query.filter_by(nickname=nickname).first():
        return _fail("该昵称已被使用", http=409)

    # 创建用户（密码加密）
    user = User(
        nickname=nickname,
        password=generate_password_hash(password),
    )
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if User.query.filter_by(nickname=nickname).first():
            return _fail("该昵称已被使用", http=409)
        raise
    return _ok({"user_id": user.id, "role": "student"}, "注册成功", http=201)


@auth_bp.post("/login")
def login():
    """三类角色统一登录。"""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not all(isinstance(data.get(key), str) for key in ("account", "password")):
        return _fail("账号和密码必须是文本")
    account, password = data["account"], data["password"]
    role = data.get("role", "student")

    if not isinstance(role, str) or role not in ROLE_MAP:
        return _fail("角色不合法")
    if role != "student":
        account = account.strip()
    if role == "student" and not valid_nickname(account):
        return _fail(NICKNAME_ERROR)
    if not account or not password:
        return _fail("账号或密码不能为空")

    # Student and administrator share the same login form. The server, not the
    # form or password alone, chooses the reserved administrator account.
    if role == "student" and account == ADMIN_NICKNAME:
        role = "admin"

    model, id_field, name_field = ROLE_MAP[role]
    user = model.query.filter(id_field == account).first()

    # 统一提示：账号或密码错误（不暴露具体哪个错）
    if not user or not check_password_hash(user.password, password):
        return _fail("账号或密码错误")

    # 状态校验（学生可能被禁用）
    status = getattr(user, "status", 1)
    if status != 1:
        return _fail("该账号已被禁用，请联系管理员")

    display_name = getattr(user, name_field.key)
    identity = f"{role}:{user.id}"
    version = (admin_session_version(user) if role == "admin" else
               teacher_session_version(user) if role == "teacher" else (user.session_version or 0))
    token = create_access_token(
        identity=identity,
        additional_claims={"role": role, "name": display_name, "version": version},
    )
    return _ok({
        "token": token,
        "role": role,
        "name": display_name,
        "user_id": user.id,
    }, "登录成功")

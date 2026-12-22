"""用户路由：个人中心相关。"""
from ..utils.time_util import format_beijing
from flask import Blueprint, jsonify, request
from sqlalchemy.exc import IntegrityError
from .. import db
from ..models import Post, Reply, Collect, PostFollow
from ..models.incentive import Inbox
from flask_jwt_extended import jwt_required

from ..models import User, PointRecord, Teacher
from ..utils.auth_util import current_identity
from ..services.rewards import CATALOG, gallery, appearance_for
from ..services.point_service import display_remark
from ..models import RewardUnlock

user_bp = Blueprint("user", __name__)


def _ok(data=None, msg="success", code=0):
    return jsonify({"code": code, "msg": msg, "data": data}), 200


@user_bp.get("/profile")
@jwt_required()
def profile():
    """当前用户公开信息：昵称、积分、等级。"""
    role, uid = current_identity()
    if role == "teacher":
        from ..models import SupportCase, ConsultationBooking, ConsultationSlot, TeacherResponse
        teacher = db.session.get(Teacher, uid)
        if teacher is None:
            return jsonify(code=1, msg="教师账号不存在"), 404
        cases = SupportCase.query.filter_by(teacher_id=uid)
        bookings = ConsultationBooking.query.join(ConsultationSlot).filter(ConsultationSlot.teacher_id == uid)
        return _ok({"role": role, "name": teacher.name, "account": teacher.job_no,
                    "overview": {"pending_cases": cases.filter_by(status="pending", origin="request").count(),
                                 "active_cases": cases.filter_by(status="active").count(),
                                 "pending_bookings": bookings.filter(ConsultationBooking.status == "pending").count(),
                                 "responses": TeacherResponse.query.filter_by(teacher_id=uid).count()}})
    if role != "student":
        return _ok({"role": role, "name": "未知", "points": 0, "level": 1})

    user = User.query.get(uid)
    if not user:
        return _ok({"role": role, "name": "未知", "points": 0, "level": 1})

    warm = Reply.query.join(Post, Post.id == Reply.post_id).filter(
        Reply.user_id == uid, Post.status == 1, Reply.hidden.isnot(True),
        Reply.result == "友善", Post.user_id != uid, Reply.content != "")
    return _ok({
        "warm_replies": warm.count(),
        "warm_adopted": warm.filter(Reply.adopted.is_(True)).count(),
        "user_id": user.id,
        "role": role,
        "name": user.nickname,
        "appearance": appearance_for([uid]).get(uid, {}),
        "points": user.points or 0,
        "level": user.level or 1,
    })


@user_bp.get("/points/records")
@jwt_required()
def point_records():
    """当前用户的积分明细。"""
    role, uid = current_identity()
    if role != "student":
        return _ok({"items": []})

    records = PointRecord.query.filter_by(user_id=uid)\
        .order_by(PointRecord.create_time.desc()).all()
    items = [{
        "change": r.change,
        "action": r.action,
        "remark": display_remark(r.remark),
        "create_time": format_beijing(r.create_time),
    } for r in records]
    return _ok({"items": items})


@user_bp.put("/profile")
@jwt_required()
def rename():
    from ..services.nickname import valid_nickname, NICKNAME_ERROR, ADMIN_NICKNAME
    role,uid = current_identity()
    if role != "student":
        return jsonify(code=1,msg="仅学生可修改昵称"),403
    data = request.get_json(silent=True)
    value = data.get("nickname") if isinstance(data, dict) else None
    if not valid_nickname(value):
        return jsonify(code=1,msg=NICKNAME_ERROR),400
    if value == ADMIN_NICKNAME:
        return jsonify(code=1,msg="该昵称已被使用"),409
    user = db.session.get(User,uid)
    user.nickname = value
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(code=1,msg="昵称已被使用"),409
    return _ok({"name":user.nickname})


@user_bp.route("/collect/<int:post_id>",methods=["PUT","DELETE"])
@jwt_required()
def collect(post_id):
    role,uid = current_identity()
    if role != "student":
        return jsonify(code=1,msg="仅学生可收藏"),403
    post = Post.query.filter_by(id=post_id).with_for_update().first()
    active = request.method == "PUT"
    if not post or (active and post.status != 1):
        return jsonify(code=1,msg="帖子不可用"),404
    entry = Collect.query.filter_by(user_id=uid,post_id=post_id).with_for_update().first()
    if active and not entry:
        db.session.add(Collect(user_id=uid,post_id=post_id))
    elif not active and entry:
        db.session.delete(entry)
    db.session.commit()
    return _ok({"collected":active})


@user_bp.get("/activity/<kind>")
@jwt_required()
def activity(kind):
    role,uid = current_identity()
    if role != "student":
        return jsonify(code=1,msg="仅学生可访问"),403
    query = Post.query.filter(Post.status==1)
    if kind == "posts":
        query = Post.query.filter(Post.status.in_((1, Post.PRIVATE)), Post.user_id==uid).order_by(Post.id.desc())
    elif kind == "collections":
        query = query.join(Collect,Collect.post_id==Post.id).filter(Collect.user_id==uid).order_by(Collect.id.desc())
    elif kind == "following":
        query = query.join(PostFollow, PostFollow.post_id == Post.id).filter(
            PostFollow.user_id == uid
        ).order_by(db.func.coalesce(Post.progress_at, Post.create_time).desc(), Post.id.desc())
    elif kind == "replies":
        query = db.session.query(Post,Reply).join(Reply,Reply.post_id==Post.id).filter(
            Post.status==1,Reply.hidden.isnot(True),Reply.user_id==uid).order_by(Reply.id.desc())
    elif kind == "messages":
        from .wellbeing import deliver_due_letters
        deliver_due_letters(uid)
        from ..services.mutual_support import deliver_checkins
        deliver_checkins(uid)
        query = Inbox.query.filter_by(user_id=uid).order_by(Inbox.id.desc())
    else:
        return jsonify(code=1,msg="未知栏目"),404
    page = max(1,request.args.get("page",1,type=int))
    total = query.count()
    items = []
    rows = query.offset((page-1)*20).limit(20).all()
    if kind=="messages":
        visible = {p.id for p in Post.query.filter(Post.status==1,Post.id.in_([r.post_id for r in rows]))}
    for row in rows:
        if kind == "messages":
            items.append(dict(id=row.id,post_id=row.post_id if row.post_id in visible else None,
                              title=row.content,read=row.is_read,time=row.created.isoformat()+"Z",kind=row.kind,reply_id=row.reply_id))
        else:
            if kind == "following":
                items.append(dict(id=row.id, post_id=row.id, title=row.title,
                                  content=row.progress_text, seeking_support=row.seeking_support,
                                  time=(row.progress_at or row.create_time).isoformat()+"Z"))
                continue
            post,reply = row if kind=="replies" else (row,None)
            items.append(dict(id=reply.id if reply else post.id,post_id=post.id,
                              is_private=post.status == Post.PRIVATE,
                              title=post.title or post.content[:30],content=(reply or post).content[:150],
                              adopted=bool(reply and reply.adopted),time=(reply or post).create_time.isoformat()+"Z"))
    response, status = _ok({"items":items,"pages":(total+19)//20,"total":total})
    if kind == "posts":
        response.headers["Cache-Control"] = "private, no-store"
    return response, status


@user_bp.get("/unread")
@jwt_required()
def unread():
    role,uid = current_identity()
    if role == "student":
        from .wellbeing import deliver_due_letters
        deliver_due_letters(uid)
        from ..services.mutual_support import deliver_checkins
        deliver_checkins(uid)
    count = Inbox.query.filter_by(user_id=uid,is_read=False).count() if role=="student" else 0
    return _ok({"count":count})


@user_bp.put("/messages/read")
@jwt_required()
def mark_read():
    role,uid = current_identity()
    if role!="student":
        return jsonify(code=1,msg="仅学生可操作"),403
    data = request.get_json() or {}
    query = Inbox.query.filter_by(user_id=uid,is_read=False)
    if data.get("all") is not True:
        if type(data.get("id")) is not int:
            return jsonify(code=1,msg="请选择消息"),400
        query = query.filter_by(id=data["id"])
    count = query.update({"is_read":True},synchronize_session=False)
    db.session.commit()
    return _ok({"changed":count})


@user_bp.post("/reports")
@jwt_required()
def submit_report():
    from ..models import Report
    role, uid = current_identity()
    if role != "student":
        return jsonify(code=1,msg="仅学生可举报"),403
    data = request.get_json() or {}
    kind, target, reason = (data.get(k) for k in ("target_type","target_id","reason"))
    if (kind not in ("post","reply") or type(target) != int or
            not isinstance(reason,str) or not 1 <= len(reason.strip()) <= 255):
        return jsonify(code=1,msg="请填写 1–255 字的举报原因"),400
    obj = (Post.query.filter_by(id=target,status=1) if kind=="post" else
           Reply.query.join(Post,Post.id==Reply.post_id).filter(
               Reply.id==target,Reply.hidden.isnot(True),Post.status==1)).with_for_update().first()
    if not obj or obj.user_id==uid:
        return jsonify(code=1,msg="无法举报该内容"),400
    values = dict(user_id=uid,target_type=kind,target_id=target,status=0)
    if Report.query.filter_by(**values).with_for_update().first():
        return jsonify(code=1,msg="已在审核中"),409
    db.session.add(Report(reason=reason.strip(),**values))
    db.session.commit()
    return _ok(msg="举报已提交")


@user_bp.put("/password")
@jwt_required()
def change_password():
    from werkzeug.security import check_password_hash, generate_password_hash
    role, uid = current_identity()
    if role not in ("student", "teacher"):
        return jsonify(code=1,msg="仅学生和教师可操作"),403
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(code=1,msg="请输入原密码和新密码"),400
    old, new = data.get("old"), data.get("new")
    model = Teacher if role == "teacher" else User
    account = model.query.filter_by(id=uid).populate_existing().with_for_update().first()
    if not account or not isinstance(old,str) or not check_password_hash(account.password,old):
        return jsonify(code=1,msg="原密码错误"),400
    if not isinstance(new,str) or not 1 <= len(new) <= 128 or new==old:
        return jsonify(code=1,msg="请输入不同的新密码（1–128 位）"),400
    account.password = generate_password_hash(new)
    if role == "student":
        account.session_version = (account.session_version or 0)+1
    db.session.commit()
    return _ok()


@user_bp.get("/rewards/<currency>")
@user_bp.route("/rewards/<currency>/<item_id>", methods=["POST", "PUT"])
@jwt_required()
def rewards(currency, item_id=None):
    role, uid = current_identity()
    if role != "student":
        return jsonify(code=1, msg="仅学生可以兑换"), 403
    if currency not in CATALOG:
        return jsonify(code=1, msg="兑换入口不存在"), 404
    user_query = User.query.filter_by(id=uid, status=1)
    if item_id is not None:
        user_query = user_query.populate_existing().with_for_update()
    user = user_query.first()
    if not user:
        return jsonify(code=1, msg="账号不可用"), 403

    state = gallery(user, currency, for_update=item_id is not None)
    if item_id is None:
        return _ok(state)
    item = next((entry for entry in state["items"] if entry["id"] == item_id), None)
    if not item:
        return jsonify(code=1, msg="该商品不属于这个兑换入口"), 404
    unlock = db.session.get(RewardUnlock, (uid, item_id), with_for_update=True)
    if request.method == "POST" and not unlock:
        if state["balance"] < item["cost"]:
            return jsonify(code=1, msg="余额不足"), 409
        if currency == "points":
            user.points -= item["cost"]
            db.session.add(PointRecord(user_id=uid, change=-item["cost"], action="redeem_cosmetic",
                                       remark=f"兑换{item['name']}"))
        unlock = RewardUnlock(user_id=uid, item=item_id, currency=currency, cost=item["cost"])
        db.session.add(unlock)
    elif request.method == "PUT":
        if not unlock:
            return jsonify(code=1, msg="请先兑换此物品"), 409
        payload = request.get_json(silent=True)
        equip = payload.get("equipped") if isinstance(payload, dict) else None
        if not isinstance(equip, bool):
            return jsonify(code=1, msg="装备状态无效"), 400
        if equip:
            sibling_ids = [i["id"] for i in state["items"] if i["kind"] == item["kind"]]
            RewardUnlock.query.filter_by(user_id=uid, currency=currency, equipped=True).filter(
                RewardUnlock.item.in_(sibling_ids), RewardUnlock.item != item_id
            ).update({RewardUnlock.equipped: False}, synchronize_session="fetch")
        unlock.equipped = equip
    db.session.commit()
    return _ok(gallery(user, currency))

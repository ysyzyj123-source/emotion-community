"""Student-teacher support: explicit consent, participant-only case data, fixed appointment slots."""
from datetime import datetime, timedelta
from functools import wraps
from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from .. import db
from ..models import (User, Teacher, Post, Reply, WarningRecord, Inbox, SupportCase,
                      SupportMessage, ConsultationSlot, ConsultationBooking, TeacherResponse, TeacherPresence)
from ..utils.auth_util import current_identity
from ..services.community import scoped_alias

support_bp = Blueprint("support", __name__)
OPEN = ("pending", "active")
BOOKED = ("pending", "confirmed")


def ok(data=None):
    return jsonify(code=0, msg="success", data=data)


def fail(msg, status=400):
    return jsonify(code=1, msg=msg), status


def allowed(*roles):
    def decorate(fn):
        @wraps(fn)
        @jwt_required()
        def wrapper(*args, **kwargs):
            role, uid = current_identity()
            if role not in roles or (role == "teacher" and not db.session.get(Teacher, uid)):
                return fail("无权操作", 403)
            return fn(role, uid, *args, **kwargs)
        return wrapper
    return decorate


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def text(value, maximum, optional=False):
    if not isinstance(value, str) or len(value.strip()) > maximum or (not optional and not value.strip()):
        return None
    return value.strip()


def stamp(value):
    return value.isoformat()+"Z" if value else None


def notify(uid, content, post_id=None, kind=None):
    db.session.add(Inbox(user_id=uid, post_id=post_id, kind=kind or ("support" if post_id is None else "teacher_reply"), content=content))


def owner_case(role, uid, case_id, lock=False):
    query = SupportCase.query.filter_by(id=case_id)
    query = query.filter_by(student_id=uid) if role == "student" else query.filter_by(teacher_id=uid)
    return (query.with_for_update() if lock else query).first()


def serialize_case(row, role):
    teacher = db.session.get(Teacher, row.teacher_id)
    student = db.session.get(User, row.student_id) if row.origin == "request" else None
    name = student.nickname if student else scoped_alias("support", row.id, row.student_id)
    result = dict(id=row.id, teacher=teacher.name, student=name, origin=row.origin,
                  status=row.status, introduction=row.introduction, created=stamp(row.created),
                  updated=stamp(row.updated), unread=row.student_unread if role=="student" else row.teacher_unread,
                  rating=row.rating, feedback=row.feedback)
    if role == "teacher":
        result.update(teacher_note=row.teacher_note, warning_id=row.warning_id)
    return result


def mark_changed(row, sender):
    row.updated = datetime.utcnow()
    if sender == "student":
        row.teacher_unread = True
    else:
        row.student_unread = True


@support_bp.get("/summary")
@allowed("student", "teacher")
def summary(role, uid):
    bookings = 0
    if role == "teacher":
        Teacher.query.filter_by(id=uid).with_for_update().one()
        presence = TeacherPresence.query.filter_by(teacher_id=uid).with_for_update().first()
        if presence:
            presence.seen_at = datetime.utcnow()
        else:
            db.session.add(TeacherPresence(teacher_id=uid))
        db.session.commit()
        count = SupportCase.query.filter_by(teacher_id=uid, teacher_unread=True).count()
        bookings = ConsultationBooking.query.join(ConsultationSlot).filter(
            ConsultationSlot.teacher_id==uid, ConsultationBooking.status=="pending",
            ConsultationSlot.starts_at>datetime.utcnow()).count()
    else:
        count = SupportCase.query.filter_by(student_id=uid, student_unread=True).count()
    return ok(dict(count=count+bookings, cases=count, bookings=bookings))


@support_bp.get("/teachers")
@allowed("student")
def teachers(role, uid):
    now = datetime.utcnow()
    rows = db.session.query(Teacher, TeacherPresence).outerjoin(TeacherPresence, TeacherPresence.teacher_id==Teacher.id).order_by(Teacher.id).all()
    return ok(dict(items=[dict(id=t.id, name=t.name, online=bool(p and p.seen_at >= now-timedelta(seconds=90)))
                          for t,p in rows]))


@support_bp.route("/cases", methods=["GET","POST"])
@allowed("student","teacher")
def cases(role, uid):
    if request.method == "GET":
        query = SupportCase.query.filter_by(student_id=uid) if role=="student" else SupportCase.query.filter_by(teacher_id=uid)
        return ok(dict(items=[serialize_case(r,role) for r in query.order_by(SupportCase.updated.desc(), SupportCase.id.desc()).all()]))
    if role != "student":
        return fail("请从人工复核后的预警发送关怀邀请",403)
    data = body()
    teacher_id = data.get("teacher_id")
    intro = text(data.get("introduction"),2000)
    if type(teacher_id) is not int or not db.session.get(Teacher,teacher_id) or intro is None:
        return fail("请选择老师并填写求助内容")
    User.query.filter_by(id=uid).with_for_update().one()
    if SupportCase.query.filter_by(student_id=uid,teacher_id=teacher_id).filter(SupportCase.status.in_(OPEN)).with_for_update().first():
        return fail("已有待处理或进行中的求助，请在原会话中沟通",409)
    row = SupportCase(student_id=uid, teacher_id=teacher_id, origin="request", introduction=intro, teacher_unread=True)
    db.session.add(row)
    db.session.commit()
    return ok(dict(id=row.id))


@support_bp.post("/invitations/<int:warning_id>")
@allowed("teacher")
def invite(role,uid,warning_id):
    intro = text(body().get("introduction"),1000)
    if intro is None:
        return fail("请填写关怀邀请内容")
    warning = WarningRecord.query.filter_by(id=warning_id).with_for_update().first()
    post = db.session.get(Post, warning.post_id) if warning else None
    if not post or post.status not in (0, 1):
        return fail("预警不存在",404)
    if warning.handled_by != uid or warning.review_outcome not in ("关注","紧急") or warning.status!="following":
        return fail("请先由本人完成人工复核并设为跟进中",403)
    source = db.session.get(Reply,warning.reply_id) if warning.reply_id is not None else db.session.get(Post,warning.post_id)
    if not source or (warning.reply_id is not None and source.post_id != warning.post_id):
        return fail("原预警作者不可用",404)
    student = User.query.filter_by(id=source.user_id,status=1).with_for_update().first()
    if not student:
        return fail("学生账号不可用",404)
    if SupportCase.query.filter_by(warning_id=warning_id).with_for_update().first():
        return fail("该预警已经发送过关怀邀请",409)
    if SupportCase.query.filter_by(student_id=student.id, teacher_id=uid).filter(SupportCase.status.in_(OPEN)).with_for_update().first():
        return fail("已有待处理或进行中的会话",409)
    row = SupportCase(student_id=student.id, teacher_id=uid, warning_id=warning.id, origin="invitation",
                      introduction=intro,student_unread=True)
    db.session.add(row)
    notify(student.id,"心理辅导老师向你发送了一份关怀邀请")
    db.session.commit()
    return ok(dict(id=row.id))


@support_bp.get("/cases/<int:case_id>")
@allowed("student","teacher")
def detail(role,uid,case_id):
    row=owner_case(role,uid,case_id)
    if not row:
        return fail("求助不存在",404)
    # Pending introductions are visible to the intended recipient; neither can chat before consent.
    messages = SupportMessage.query.filter_by(case_id=row.id).order_by(SupportMessage.id).all()
    result=serialize_case(row,role)
    result["messages"]=[dict(id=m.id, sender=m.sender_role, content=m.content, created=stamp(m.created)) for m in messages]
    return ok(result)


@support_bp.put("/cases/<int:case_id>/read")
@allowed("student","teacher")
def read_case(role,uid,case_id):
    row=owner_case(role,uid,case_id,True)
    if not row:
        return fail("求助不存在",404)
    if role=="student":
        row.student_unread=False
    else:
        row.teacher_unread=False
    db.session.commit()
    return ok()


@support_bp.put("/cases/<int:case_id>/status")
@allowed("student","teacher")
def transition(role,uid,case_id):
    row=owner_case(role,uid,case_id,True)
    if not row:
        return fail("求助不存在",404)
    action=body().get("action")
    recipient="teacher" if row.origin=="request" else "student"
    if row.status=="pending" and action in ("accept","decline") and role==recipient:
        row.status="active" if action=="accept" else "declined"
    elif row.status=="pending" and action=="cancel" and role!=recipient:
        row.status="cancelled"
    elif row.status=="active" and action=="close":
        row.status="closed"
    else:
        return fail("当前状态不允许此操作",409)
    mark_changed(row,role)
    if role=="teacher":
        notify(row.student_id,{"active":"老师已接收你的求助","declined":"老师暂时无法接收本次求助","cancelled":"老师已撤回关怀邀请","closed":"本次师生求助已结束"}[row.status])
    db.session.commit()
    return ok(dict(status=row.status))


@support_bp.post("/cases/<int:case_id>/messages")
@allowed("student","teacher")
def message(role,uid,case_id):
    content=text(body().get("content"),3000)
    if content is None:
        return fail("消息不能为空且不超过 3000 字")
    row=owner_case(role,uid,case_id,True)
    if not row:
        return fail("求助不存在",404)
    if row.status!="active":
        return fail("双方同意建立会话后才可发送消息",409)
    db.session.add(SupportMessage(case_id=row.id,sender_role=role,content=content))
    mark_changed(row,role)
    db.session.commit()
    return ok()


@support_bp.put("/cases/<int:case_id>/note")
@allowed("teacher")
def note(role,uid,case_id):
    row=owner_case(role,uid,case_id,True)
    if not row:
        return fail("求助不存在",404)
    value=text(body().get("note"),4000,True)
    if value is None or row.status not in ("active","closed"):
        return fail("仅进行中或结束的求助可记录辅导备注")
    row.teacher_note=value
    db.session.commit()
    return ok()


@support_bp.put("/cases/<int:case_id>/feedback")
@allowed("student")
def feedback(role,uid,case_id):
    row=owner_case(role,uid,case_id,True)
    if not row:
        return fail("求助不存在",404)
    data=body()
    rating=data.get("rating")
    value=text(data.get("feedback",""),2000,True)
    if row.status!="closed" or row.rating is not None or type(rating) is not int or not 1<=rating<=5 or value is None:
        return fail("仅已结束的求助可提交一次 1–5 星反馈")
    row.rating=rating
    row.feedback=value
    mark_changed(row,role)
    db.session.commit()
    return ok()


def serialize_slot(slot, booked=False):
    return dict(id=slot.id, teacher=db.session.get(Teacher,slot.teacher_id).name,
                teacher_id=slot.teacher_id, starts_at=stamp(slot.starts_at),
                ends_at=stamp(slot.starts_at+timedelta(minutes=30)),mode=slot.mode,
                available=bool(slot.enabled and not booked and slot.starts_at>datetime.utcnow()))


@support_bp.route("/slots",methods=["GET","POST"])
@allowed("student","teacher")
def slots(role,uid):
    now=datetime.utcnow()
    active = ConsultationBooking.query.filter(ConsultationBooking.status.in_(BOOKED))
    if request.method=="GET":
        query=ConsultationSlot.query.filter(ConsultationSlot.starts_at>now)
        if role=="teacher":
            query=query.filter_by(teacher_id=uid)
        else:
            query=query.filter_by(enabled=True)
        booked={r.slot_id for r in active.all()}
        items=[serialize_slot(s,s.id in booked) for s in query.order_by(ConsultationSlot.starts_at).all()]
        return ok(dict(items=items if role=="teacher" else [s for s in items if s["available"]]))
    if role!="teacher":
        return fail("仅老师可发布可预约时间",403)
    data=body()
    mode=text(data.get("mode"),120)
    try:
        value=datetime.fromisoformat(data.get("starts_at","").replace("Z","+00:00"))
        if value.tzinfo is None:
            raise ValueError()
        from datetime import timezone
        value=value.astimezone(timezone.utc).replace(tzinfo=None)
    except (ValueError,TypeError,AttributeError,OverflowError):
        return fail("请选择有效时间")
    if mode is None or value<=now or value>now+timedelta(days=90) or value.minute not in (0,30) or value.second or value.microsecond:
        return fail("请选择未来 90 天内整点或半点的 30 分钟时段并填写咨询方式")
    Teacher.query.filter_by(id=uid).with_for_update().one()
    slot=ConsultationSlot.query.filter_by(teacher_id=uid,starts_at=value).with_for_update().first()
    if slot and slot.enabled:
        return fail("该时间已经发布",409)
    if slot:
        slot.enabled=True
        slot.mode=mode
    else:
        slot=ConsultationSlot(teacher_id=uid,starts_at=value,mode=mode)
        db.session.add(slot)
    db.session.commit()
    return ok(dict(id=slot.id))


@support_bp.delete("/slots/<int:slot_id>")
@allowed("teacher")
def disable_slot(role,uid,slot_id):
    slot=ConsultationSlot.query.filter_by(id=slot_id,teacher_id=uid).with_for_update().first()
    if not slot:
        return fail("时段不存在",404)
    if ConsultationBooking.query.filter_by(slot_id=slot.id).filter(ConsultationBooking.status.in_(BOOKED)).with_for_update().first():
        return fail("请先处理已有预约",409)
    slot.enabled=False
    db.session.commit()
    return ok()


@support_bp.route("/bookings",methods=["GET","POST"])
@allowed("student","teacher")
def bookings(role,uid):
    if request.method=="GET":
        query=db.session.query(ConsultationBooking,ConsultationSlot).join(ConsultationSlot)
        query=query.filter(ConsultationBooking.student_id==uid) if role=="student" else query.filter(ConsultationSlot.teacher_id==uid)
        items=[dict(id=b.id,status=b.status,reason=b.reason,student=scoped_alias("booking", b.id, b.student_id),
                    **{k:v for k,v in serialize_slot(s,True).items() if k!="id"}) for b,s in query.order_by(ConsultationSlot.starts_at.desc(),ConsultationBooking.id.desc()).all()]
        return ok(dict(items=items))
    if role!="student":
        return fail("仅学生可预约",403)
    data=body()
    slot_id=data.get("slot_id")
    reason=text(data.get("reason",""),1000,True)
    if type(slot_id) is not int or reason is None:
        return fail("请选择预约时段")
    User.query.filter_by(id=uid).with_for_update().one()
    slot=ConsultationSlot.query.filter_by(id=slot_id,enabled=True).with_for_update().first()
    if not slot or slot.starts_at<=datetime.utcnow():
        return fail("时段已不可预约",409)
    if ConsultationBooking.query.filter_by(slot_id=slot.id).filter(ConsultationBooking.status.in_(BOOKED)).with_for_update().first():
        return fail("时段已被预约",409)
    if ConsultationBooking.query.join(ConsultationSlot).filter(ConsultationBooking.student_id==uid,ConsultationBooking.status.in_(BOOKED),
            ConsultationSlot.starts_at==slot.starts_at).with_for_update().first():
        return fail("你在该时段已有预约",409)
    booking=ConsultationBooking(slot_id=slot.id,student_id=uid,reason=reason)
    db.session.add(booking)
    db.session.commit()
    return ok(dict(id=booking.id))


@support_bp.put("/bookings/<int:booking_id>/status")
@allowed("student","teacher")
def booking_status(role,uid,booking_id):
    query=db.session.query(ConsultationBooking,ConsultationSlot).join(ConsultationSlot).filter(ConsultationBooking.id==booking_id)
    query=query.filter(ConsultationBooking.student_id==uid) if role=="student" else query.filter(ConsultationSlot.teacher_id==uid)
    result=query.with_for_update().first()
    if not result:
        return fail("预约不存在",404)
    booking,slot=result
    action=body().get("action")
    future=slot.starts_at>datetime.utcnow()
    if role=="teacher" and booking.status=="pending" and action=="confirm" and future:
        booking.status="confirmed"
    elif role=="teacher" and booking.status=="pending" and action=="decline":
        booking.status="declined"
    elif booking.status in BOOKED and action=="cancel":
        booking.status="cancelled"
    elif role=="teacher" and booking.status=="confirmed" and action=="complete" and not future:
        booking.status="completed"
    else:
        return fail("当前预约状态不允许此操作",409)
    if role=="teacher":
        notify(booking.student_id,{"confirmed":"老师已确认你的咨询预约","declined":"老师未能接受本次预约","cancelled":"老师已取消本次预约","completed":"老师已标记本次咨询完成"}[booking.status],kind="support_booking")
    db.session.commit()
    return ok(dict(status=booking.status))


@support_bp.route("/responses/<int:post_id>",methods=["GET","POST"])
@allowed("student","teacher","admin")
def responses(role,uid,post_id):
    post=Post.query.filter_by(id=post_id,status=1).first()
    if not post:
        return fail("帖子不可用",404)
    if request.method=="GET":
        rows=TeacherResponse.query.filter_by(post_id=post_id).order_by(TeacherResponse.id).all()
        return ok(dict(items=[dict(id=r.id,teacher=db.session.get(Teacher,r.teacher_id).name,content=r.content,
                                   created=stamp(r.created),can_delete=role=="admin" or role=="teacher" and r.teacher_id==uid) for r in rows]))
    if role!="teacher":
        return fail("仅认证老师可发布专业回应",403)
    content=text(body().get("content"),3000)
    if content is None:
        return fail("回应不能为空且不超过 3000 字")
    row=TeacherResponse(post_id=post_id,teacher_id=uid,content=content)
    db.session.add(row)
    notify(post.user_id,"你的帖子收到一条教师专业回应",post.id)
    db.session.commit()
    return ok(dict(id=row.id))


@support_bp.delete("/responses/item/<int:response_id>")
@allowed("teacher","admin")
def delete_response(role,uid,response_id):
    row=TeacherResponse.query.filter_by(id=response_id).with_for_update().first()
    if not row or (role=="teacher" and row.teacher_id!=uid):
        return fail("回应不存在",404)
    db.session.delete(row)
    db.session.commit()
    return ok()

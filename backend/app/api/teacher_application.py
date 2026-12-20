"""Public application and admin-only certification review."""
import random
import re
from datetime import datetime, timedelta
from flask import request
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash, check_password_hash

from .auth import auth_bp, _ok as auth_ok, _fail as auth_fail
from .admin import admin_bp, _ok, _fail
from .. import db
from ..models import Teacher, TeacherApplication, AdminLog
from ..utils.auth_util import current_identity
from ..services.certification_mail import send_notice

INITIAL_PASSWORD = "123456"


@auth_bp.post("/teacher-applications")
def apply_teacher():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return auth_fail("请填写申请信息")
    fields = {}
    for key, limit in (("name", 64), ("email", 254), ("institution", 150),
                       ("qualification", 200), ("resume", 6000)):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
            return auth_fail("请完整填写教师信息，履历最多6000字")
        fields[key] = value.strip()
    email = fields["email"].lower()
    if not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", email):
        return auth_fail("请输入有效的邮箱")
    fields["email"] = email
    db.session.add(TeacherApplication(**fields, active_email=email))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return auth_fail("该邮箱已有待审核或已认证申请", http=409)
    return auth_ok(None, "申请已提交", http=201)


def serialize(row):
    def date(value):
        return value.isoformat() + "Z" if value else None
    teacher = db.session.get(Teacher, row.teacher_id) if row.teacher_id else None
    return dict(id=row.id, name=row.name, email=row.email, institution=row.institution,
                qualification=row.qualification, resume=row.resume, status=row.status,
                job_no=teacher.job_no if teacher else None, remark=row.remark,
                created=date(row.created), reviewed=date(row.reviewed),
                mail_status=row.mail_status, mail_sent=date(row.mail_sent))


@admin_bp.get("/manage/teacher-applications")
def list_applications():
    query = TeacherApplication.query
    status = request.args.get("status")
    if status in ("pending", "approved", "rejected"):
        query = query.filter_by(status=status)
    page = max(1, request.args.get("page", 1, type=int))
    size = max(1, min(50, request.args.get("page_size", 10, type=int)))
    items = query.order_by(TeacherApplication.created.desc(), TeacherApplication.id.desc()).paginate(
        page=page, per_page=size, error_out=False)
    return _ok(dict(items=[serialize(row) for row in items.items], total=items.total,
                    pending=TeacherApplication.query.filter_by(status="pending").count()))


def new_teacher(name):
    used = {job for (job,) in db.session.query(Teacher.job_no).all()}
    choices = [f"T{i:04d}" for i in range(10000) if f"T{i:04d}" not in used]
    random.SystemRandom().shuffle(choices)
    for job in choices:
        try:
            with db.session.begin_nested():
                teacher = Teacher(name=name, job_no=job, password=generate_password_hash(INITIAL_PASSWORD))
                db.session.add(teacher)
                db.session.flush()
            return teacher
        except IntegrityError:
            continue
    return None


def deliver(application_id):
    row = db.session.get(TeacherApplication, application_id, with_for_update=True)
    if not row or row.status == "pending":
        return _fail("申请尚未审核", 409)
    if row.mail_status == "sent":
        return _ok(serialize(row))
    if row.mail_status == "sending" and row.mail_attempted and row.mail_attempted > datetime.utcnow()-timedelta(minutes=5):
        return _fail("邮件正在发送，请稍后刷新", 409)
    teacher = db.session.get(Teacher, row.teacher_id) if row.teacher_id else None
    if row.status == "approved" and (not teacher or not check_password_hash(teacher.password, INITIAL_PASSWORD)):
        return _fail("教师初始密码已变更，不能重发初始密码", 409)
    row.mail_status = "sending"
    row.mail_attempted = datetime.utcnow()
    db.session.commit()
    try:
        send_notice(row, teacher.job_no if teacher else None)
        row.mail_status = "sent"
        row.mail_sent = datetime.utcnow()
    except Exception:
        # Never log SMTP responses, authorization codes or recipient data.
        row.mail_status = "failed"
    db.session.commit()
    return _ok(serialize(row), "审核结果已保存")


@admin_bp.put("/manage/teacher-applications/<int:application_id>")
def review_application(application_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get("action") not in ("approve", "reject", "retry"):
        return _fail("操作不合法")
    action = data["action"]
    if action == "retry":
        return deliver(application_id)
    remark = data.get("remark", "")
    if not isinstance(remark, str) or len(remark.strip()) > 500:
        return _fail("审核意见最长500字")
    row = db.session.get(TeacherApplication, application_id, with_for_update=True)
    if not row:
        return _fail("申请不存在", 404)
    if row.status != "pending":
        return _fail("申请已审核，请刷新", 409)
    if action == "approve":
        teacher = new_teacher(row.name)
        if teacher is None:
            db.session.rollback()
            return _fail("工号不足，请联系管理员", 409)
        row.teacher_id = teacher.id
        row.status = "approved"
    else:
        row.status = "rejected"
        row.active_email = None
    row.remark = remark.strip()
    row.reviewed = datetime.utcnow()
    row.reviewer_id = current_identity()[1]
    row.mail_status = "pending"
    db.session.add(AdminLog(admin_id=row.reviewer_id, action=f"teacher application {row.id} {action}"))
    db.session.commit()
    return deliver(application_id)

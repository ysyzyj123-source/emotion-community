"""Consent-based teacher/student assistance, separate from public posts and private diaries."""
from datetime import datetime
from .. import db


class SupportCase(db.Model):
    __tablename__ = "support_case"
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey("teacher.id"), nullable=False)
    warning_id = db.Column(db.Integer, db.ForeignKey("warning.id"), unique=True)
    origin = db.Column(db.String(16), nullable=False)
    status = db.Column(db.String(16), nullable=False, default="pending")
    introduction = db.Column(db.Text, nullable=False)
    teacher_note = db.Column(db.Text)
    student_unread = db.Column(db.Boolean, nullable=False, default=False)
    teacher_unread = db.Column(db.Boolean, nullable=False, default=False)
    rating = db.Column(db.Integer)
    feedback = db.Column(db.Text)
    created = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class SupportMessage(db.Model):
    __tablename__ = "support_message"
    id = db.Column(db.Integer, primary_key=True)
    case_id = db.Column(db.Integer, db.ForeignKey("support_case.id"), nullable=False)
    sender_role = db.Column(db.String(16), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class ConsultationSlot(db.Model):
    __tablename__ = "consultation_slot"
    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("teacher.id"), nullable=False)
    starts_at = db.Column(db.DateTime, nullable=False)
    mode = db.Column(db.String(120), nullable=False)
    enabled = db.Column(db.Boolean, nullable=False, default=True)
    __table_args__ = (db.UniqueConstraint("teacher_id", "starts_at", name="uq_teacher_slot_start"),)


class ConsultationBooking(db.Model):
    __tablename__ = "consultation_booking"
    id = db.Column(db.Integer, primary_key=True)
    slot_id = db.Column(db.Integer, db.ForeignKey("consultation_slot.id"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    status = db.Column(db.String(16), nullable=False, default="pending")
    reason = db.Column(db.Text, nullable=False)
    created = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class TeacherResponse(db.Model):
    __tablename__ = "teacher_response"
    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey("post.id"), nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey("teacher.id"), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class TeacherPresence(db.Model):
    __tablename__ = "teacher_presence"
    teacher_id = db.Column(db.Integer, db.ForeignKey("teacher.id"), primary_key=True)
    seen_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

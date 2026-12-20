"""Teacher certification requests; personal data is restricted to administrators."""
from datetime import datetime
from .. import db


class TeacherApplication(db.Model):
    __tablename__ = "teacher_application"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), nullable=False)
    email = db.Column(db.String(254), nullable=False)
    active_email = db.Column(db.String(254), unique=True)
    institution = db.Column(db.String(150), nullable=False)
    qualification = db.Column(db.String(200), nullable=False)
    resume = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(16), nullable=False, default="pending", index=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("teacher.id"), unique=True)
    reviewer_id = db.Column(db.Integer, db.ForeignKey("admin.id"))
    remark = db.Column(db.String(500))
    created = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    reviewed = db.Column(db.DateTime)
    mail_status = db.Column(db.String(16), nullable=False, default="none")
    mail_attempted = db.Column(db.DateTime)
    mail_sent = db.Column(db.DateTime)

"""预警记录模型。"""
from datetime import datetime
from .. import db


class WarningRecord(db.Model):
    """风险预警记录（教师端 AI 风险工作台）。"""
    __tablename__ = "warning"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    post_id = db.Column(db.Integer, db.ForeignKey("post.id"), nullable=False)
    reply_id = db.Column(db.Integer, nullable=True)  # 删除回复后仍保留预警来源编号
    review_reason = db.Column(db.String(160))
    review_outcome = db.Column(db.String(16))
    emergency = db.Column(db.String(16))  # 紧急等级：关注/紧急
    status = db.Column(db.String(20), default="pending")  # pending/following/resolved
    handled_by = db.Column(db.Integer, db.ForeignKey("teacher.id"))  # 处理人
    handled_at = db.Column(db.DateTime)  # 处理时间
    handle_remark = db.Column(db.Text)  # 处理备注
    create_time = db.Column(db.DateTime, default=datetime.utcnow)


class WarningEvent(db.Model):
    """每次教师跟进独立保存，原始分析结果不随人工判断改变。"""
    __tablename__ = "warning_event"
    id = db.Column(db.Integer, primary_key=True)
    warning_id = db.Column(db.Integer, db.ForeignKey("warning.id"), nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey("teacher.id"), nullable=False)
    status = db.Column(db.String(20), nullable=False)
    outcome = db.Column(db.String(16))
    remark = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

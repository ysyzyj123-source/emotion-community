"""预警记录模型。"""
from datetime import datetime
from .. import db


class WarningRecord(db.Model):
    """风险预警记录（教师端 AI 风险工作台）。"""
    __tablename__ = "warning"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    post_id = db.Column(db.Integer, db.ForeignKey("post.id"), nullable=False)
    emergency = db.Column(db.String(16))  # 紧急等级：关注/紧急
    status = db.Column(db.String(20), default="pending")  # pending/following/resolved
    handled_by = db.Column(db.Integer, db.ForeignKey("teacher.id"))  # 处理人
    handled_at = db.Column(db.DateTime)  # 处理时间
    handle_remark = db.Column(db.Text)  # 处理备注
    create_time = db.Column(db.DateTime, default=datetime.utcnow)

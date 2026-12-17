"""激励与反馈模型：积分、举报、反馈、通知。"""
from datetime import datetime
from .. import db


class PointRecord(db.Model):
    """积分记录。"""
    __tablename__ = "point_record"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    change = db.Column(db.Integer, nullable=False)  # 变动值
    action = db.Column(db.String(32))  # 行为类型：发帖/被回复/回复被采纳等
    remark = db.Column(db.String(255))
    create_time = db.Column(db.DateTime, default=datetime.utcnow)


class Report(db.Model):
    """举报。"""
    __tablename__ = "report"
    resolution = db.Column(db.String(16))

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    target_type = db.Column(db.String(16))  # post/reply
    target_id = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(255))
    status = db.Column(db.Integer, default=0)  # 0=待处理 1=已处理
    create_time = db.Column(db.DateTime, default=datetime.utcnow)


class Feedback(db.Model):
    """功能反馈。"""
    __tablename__ = "feedback"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    type = db.Column(db.String(16))  # suggestion/bug
    content = db.Column(db.Text)
    status = db.Column(db.Integer, default=0)
    create_time = db.Column(db.DateTime, default=datetime.utcnow)


class Notice(db.Model):
    """通知。"""
    __tablename__ = "notice"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    content = db.Column(db.String(500))
    create_time = db.Column(db.DateTime, default=datetime.utcnow)


class ReplyLike(db.Model):
    """保留取消状态，重复点赞不产生新奖励。"""
    __tablename__ = "reply_like"
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    reply_id = db.Column(db.Integer, db.ForeignKey("reply.id", ondelete="CASCADE"), primary_key=True)
    active = db.Column(db.Boolean, nullable=False, default=True)


class Inbox(db.Model):
    __tablename__ = "inbox"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    post_id = db.Column(db.Integer, db.ForeignKey("post.id"), nullable=False)
    kind = db.Column(db.String(16))
    reply_id = db.Column(db.Integer)
    content = db.Column(db.String(160), nullable=False)
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    __table_args__ = (db.Index("ix_inbox_owner", "user_id", "is_read", "id"),)


class RewardClaim(db.Model):
    """仅保留已结算行为的摘要，删除原回复也不会释放重复奖励。"""
    __tablename__ = "reward_claim"
    claim_key = db.Column(db.String(64), primary_key=True)
    created = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class HelpCredit(db.Model):
    """跨帖子永久保留的互助认可，每对账号仅计一次。"""
    pair_key = db.Column(db.String(64), primary_key=True)
    recipient_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)


class RewardUnlock(db.Model):
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    item = db.Column(db.String(32), primary_key=True)
    currency = db.Column(db.String(12), nullable=False)
    cost = db.Column(db.Integer, nullable=False)
    equipped = db.Column(db.Boolean, nullable=False, default=False)

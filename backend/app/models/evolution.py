"""Numeric features only. No copies of messages, private diaries or teacher chats."""
from datetime import datetime
from .. import db


class EmotionEvent(db.Model):
    __tablename__ = 'emotion_event'
    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), index=True, nullable=False)
    reply_id = db.Column(db.Integer, unique=True)
    kind = db.Column(db.String(16), nullable=False)
    created = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    features = db.Column(db.JSON, nullable=False)


class EmotionSnapshot(db.Model):
    __tablename__ = 'emotion_snapshot'
    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), index=True, nullable=False)
    created = db.Column(db.DateTime, nullable=False)
    version = db.Column(db.String(32), nullable=False)
    state = db.Column(db.JSON, nullable=False)


class EmotionFeedback(db.Model):
    __tablename__ = 'emotion_feedback'
    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), index=True, nullable=False)
    stage = db.Column(db.Integer, nullable=False)
    created = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    mood = db.Column(db.String(16), nullable=False)
    helpful = db.Column(db.Boolean)
    needs_help = db.Column(db.Boolean, default=False, nullable=False)
    case_id = db.Column(db.Integer, db.ForeignKey('support_case.id'))
    conflict = db.Column(db.Boolean, default=False, nullable=False)


class EmotionEvaluation(db.Model):
    __tablename__ = 'emotion_evaluation'
    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), index=True, nullable=False)
    feedback_id = db.Column(db.Integer, db.ForeignKey('emotion_feedback.id'), unique=True)
    stage = db.Column(db.Integer, nullable=False)
    version = db.Column(db.String(32), nullable=False)
    predictions = db.Column(db.JSON, nullable=False)
    actual = db.Column(db.Float, nullable=False)
    __table_args__ = (db.UniqueConstraint('post_id','stage',name='uq_evaluation_stage'),)

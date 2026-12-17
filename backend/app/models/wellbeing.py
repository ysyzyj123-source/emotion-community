"""Private wellbeing records and anonymous community interactions."""
from datetime import datetime
from .. import db


class MoodDay(db.Model):
    __tablename__ = "mood_day"
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    day = db.Column(db.Date, primary_key=True)
    weather = db.Column(db.String(16))
    diary = db.Column(db.Text)
    ai_label = db.Column(db.String(16))


class FutureLetter(db.Model):
    __tablename__ = "future_letter"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    open_day = db.Column(db.Date, nullable=False)
    title = db.Column(db.String(100), nullable=False)
    content = db.Column(db.Text, nullable=False)
    notified = db.Column(db.Boolean, nullable=False, default=False)
    created = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class AnonymousHug(db.Model):
    __tablename__ = "anonymous_hug"
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey("post.id"), primary_key=True)
    kind = db.Column(db.String(16))


class WarmFavorite(db.Model):
    __tablename__ = "warm_favorite"
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    reply_id = db.Column(db.Integer, db.ForeignKey("reply.id"), primary_key=True)
    folder = db.Column(db.String(32), nullable=False, default="未分类")
    created = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

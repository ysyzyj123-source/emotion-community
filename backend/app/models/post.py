"""社区相关内容模型：板块、帖子、回复、收藏。"""
from datetime import datetime
from .. import db


class Category(db.Model):
    """板块：学业、情感、求职、生活。"""
    __tablename__ = "category"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(32), unique=True, nullable=False)
    description = db.Column(db.String(255))
    sort = db.Column(db.Integer, default=0)  # 排序
    status = db.Column(db.Integer, default=1)
    is_fallback = db.Column(db.Boolean, default=False)  # 是否为兜底板块(如"生活",LDA认不出时归此)


class Post(db.Model):
    """帖子。"""
    __tablename__ = "post"
    PRIVATE = 3

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    category_id = db.Column(db.Integer, db.ForeignKey("category.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    sentiment_label = db.Column(db.String(16))  # 情绪标签：正向/负向
    sentiment_conf = db.Column(db.Float)  # 情感置信度
    emergency = db.Column(db.String(16))  # 紧急程度：正常/关注/紧急
    emergency_level = db.Column(db.Integer)  # 紧急级别 0正常/1关注/2紧急
    emergency_conf = db.Column(db.Float)  # 紧急置信度
    category_label = db.Column(db.String(32))  # LDA 话题标签
    model_version = db.Column(db.String(32))  # 情感模型版本(v2_final)
    risk_keyword_hit = db.Column(db.Boolean, default=False)  # 命中高危词(证据标记)
    seeking_support = db.Column(db.Boolean)
    progress_text = db.Column(db.String(200))
    progress_at = db.Column(db.DateTime)
    tags = db.Column(db.String(255))  # 作者填的 tag（可多个，如"#吃瓜 #八楼409"，空格/逗号分隔）
    emotion_value = db.Column(db.Float, default=0.0)  # 帖子整体情感值(-10~+10)，初始=贴主发帖分值，随评论加减
    status = db.Column(db.Integer, default=1)  # 1=正常 0=下架 2=作者删除 3=仅作者可见
    create_time = db.Column(db.DateTime, default=datetime.utcnow)


class Reply(db.Model):
    """回复。"""
    __tablename__ = "reply"
    hidden = db.Column(db.Boolean, default=False)

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    post_id = db.Column(db.Integer, db.ForeignKey("post.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey("reply.id"), nullable=True)  # 父回复（楼中楼），最顶层为NULL
    content = db.Column(db.Text, nullable=False)
    result = db.Column(db.String(16))  # 友善度检测（友善/中性/攻击）
    aggression = db.Column(db.Float, default=0.0)  # 攻击值 0~1
    sunshine = db.Column(db.Float, default=0.0)    # 阳光值 0~1
    adopted = db.Column(db.Boolean, default=False)  # 是否被楼主采纳
    pinned = db.Column(db.Boolean, default=False)
    like_count = db.Column(db.Integer, default=0)
    ai_sentiment = db.Column(db.String(20))  # 评论 AI 情感（5051 BERT）
    ai_valence = db.Column(db.Float)  # 评论 AI 情感值 -1~+1
    ai_confidence = db.Column(db.Float)  # 评论 AI 置信度
    ai_model_version = db.Column(db.String(100))  # 评论情感模型版本
    create_time = db.Column(db.DateTime, default=datetime.utcnow)


class Collect(db.Model):
    """收藏（普通用户 <-> 帖子 多对多）。"""
    __tablename__ = "collect"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    post_id = db.Column(db.Integer, db.ForeignKey("post.id"), nullable=False)
    create_time = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (db.UniqueConstraint("user_id", "post_id", name="uq_collect"),)


class PostSentimentState(db.Model):
    """帖子动态情感状态（原帖初始 + 评论加权 + 当前）。"""
    __tablename__ = "post_sentiment_state"

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    post_id = db.Column(db.Integer, db.ForeignKey("post.id"), nullable=False, unique=True)
    initial_valence = db.Column(db.Float, nullable=False)  # 原帖初始情感 -1~+1
    comment_valence = db.Column(db.Float, default=0.0)  # 加权评论情感 -1~+1
    current_valence = db.Column(db.Float, nullable=False)  # 当前动态情感 -1~+1
    comment_count = db.Column(db.Integer, default=0)  # 评论数
    model_version = db.Column(db.String(100))  # 动态情感模型版本
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class PostFollow(db.Model):
    post_id = db.Column(db.Integer, db.ForeignKey("post.id"), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)


class PostReturn(db.Model):
    post_id = db.Column(db.Integer, db.ForeignKey("post.id"), primary_key=True)
    first_at = db.Column(db.DateTime, nullable=False)


class PostSupport(db.Model):
    __tablename__ = 'post_support'
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), primary_key=True)
    intent = db.Column(db.String(20))
    mood = db.Column(db.String(20))
    helpful = db.Column(db.Boolean)
    feedback_at = db.Column(db.DateTime)
    reminded_at = db.Column(db.DateTime)


class ReplyReaction(db.Model):
    __tablename__ = 'reply_reaction'
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), primary_key=True)
    reply_id = db.Column(db.Integer, db.ForeignKey('reply.id', ondelete='CASCADE'), primary_key=True)
    kind = db.Column(db.String(16), primary_key=True)

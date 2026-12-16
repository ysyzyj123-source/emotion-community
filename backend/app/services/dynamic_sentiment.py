"""讨论氛围 V2。评论的总影响随有效权重饱和，随时间衰减。"""
import math
from datetime import datetime

from .. import db
from ..models import Post, Reply, PostSentimentState

LAMBDA = 0.03      # 时间衰减系数（小时）
LIKE_CAP = 0.30    # 点赞权重上限增量
LIKE_RATE = 0.05   # 每点赞增量
OWNER_REPLY_BONUS = 0.20  # 楼主回复该评论的权重加成
MAX_WEIGHT = 1.50  # 互动权重上限
MODEL_VERSION = "dynamic_sentiment_v2"


def time_decay(created_at, now=None, lam=LAMBDA):
    """时间衰减：越新影响越大。刚发布≈1, 24h≈0.49, 48h≈0.24。"""
    now = now or datetime.utcnow()
    if not created_at:
        return 0.0
    hours = max((now - created_at).total_seconds() / 3600.0, 0)
    return math.exp(-lam * hours)


def interaction_weight(comment, owner_replied=False):
    """互动权重：基础1.0 + 点赞加成 + 楼主回复加成。"""
    w = 1.0
    likes = comment.like_count or 0
    w += min(likes * LIKE_RATE, LIKE_CAP)
    if owner_replied:
        w += OWNER_REPLY_BONUS
    return min(w, MAX_WEIGHT)


def _comment_valence(comment):
    """评论的 AI 情感值（-1~+1）。优先用 ai_valence，否则用 aggression/sunshine 推导。"""
    if comment.ai_valence is not None:
        return max(-1.0, min(1.0, float(comment.ai_valence)))
    # 回退：阳光值 - 攻击值（0~1范围映射到 -1~+1）
    return max(-1.0, min(1.0, (comment.sunshine or 0.0) - (comment.aggression or 0.0)))


def discussion(initial, comments, owner_id, now):
    responded = {c.parent_id for c in comments if c.user_id == owner_id and c.parent_id}
    weighted = total = 0.0
    for c in comments:
        w = interaction_weight(c, c.id in responded and c.user_id != owner_id) * time_decay(c.create_time, now)
        weighted += _comment_valence(c) * w
        total += w
    mean = weighted / total if total else 0.0
    beta = -0.6 * math.expm1(-total / 5)
    return mean, (1 - beta) * initial + beta * mean


def live_discussion(post, initial, now=None):
    comments = Reply.query.filter_by(post_id=post.id).filter(Reply.hidden.isnot(True)).all()
    mean, current = discussion(initial, comments, post.user_id, now or datetime.utcnow())
    return mean, current, len(comments)


def update_post_dynamic_sentiment(post_id, now=None, commit=True):
    """全量重算帖子的动态情感并更新 post_sentiment_state。"""
    post = Post.query.get(post_id)
    if not post:
        return None

    initial_valence = _initial_valence(post)
    comment_valence, current_valence, comment_count = live_discussion(post, initial_valence, now)
    state = PostSentimentState.query.filter_by(post_id=post_id).first()
    if not state:
        state = PostSentimentState(post_id=post_id)
        db.session.add(state)
    state.initial_valence = round(initial_valence, 4)
    state.comment_valence = round(comment_valence, 4)
    state.current_valence = round(current_valence, 4)
    state.comment_count = comment_count
    state.model_version = MODEL_VERSION
    if commit:
        db.session.commit()
    return state


def _initial_valence(post):
    """原帖初始情绪（-1~+1）。优先用 SentimentResult 的 valence，否则 emotion_value 归一化。"""
    from ..models import SentimentResult
    senti = SentimentResult.query.filter_by(target_id=post.id, target_type="post").first()
    if senti and senti.valence is not None:
        # valence 是 -10~+10，归一化到 -1~+1
        return max(-1.0, min(1.0, float(senti.valence) / 10.0))
    ev = post.emotion_value
    if ev is not None:
        return max(-1.0, min(1.0, float(ev) / 10.0))
    return 0.0

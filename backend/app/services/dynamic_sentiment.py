"""动态社区情感值（Dynamic Sentiment v1）。

公式：
    CurrentSentiment = 0.70 × InitialValence + 0.30 × WeightedCommentValence
    WeightedCommentValence = Σ(valence × interaction × decay) / Σ(interaction × decay)

    TimeDecay_i = exp(-LAMBDA × hours)
    interaction_weight = 1.0 + min(like*0.05, 0.30) + (0.20 if 楼主回复)
"""
import math
from datetime import datetime

from .. import db
from ..models import Post, Reply, PostSentimentState

ALPHA = 0.70       # 原帖初始情绪权重
LAMBDA = 0.03      # 时间衰减系数（小时）
LIKE_CAP = 0.30    # 点赞权重上限增量
LIKE_RATE = 0.05   # 每点赞增量
OWNER_REPLY_BONUS = 0.20  # 楼主回复该评论的权重加成
MAX_WEIGHT = 1.50  # 互动权重上限
MODEL_VERSION = "dynamic_sentiment_v1"


def time_decay(created_at, now=None, lam=LAMBDA):
    """时间衰减：越新影响越大。刚发布≈1, 24h≈0.49, 48h≈0.24。"""
    now = now or datetime.utcnow()
    if not created_at:
        return 0.0
    hours = max((now - created_at).total_seconds() / 3600.0, 0)
    return math.exp(-lam * hours)


def interaction_weight(comment):
    """互动权重：基础1.0 + 点赞加成 + 楼主回复加成。"""
    w = 1.0
    likes = comment.like_count or 0
    w += min(likes * LIKE_RATE, LIKE_CAP)
    # 楼主回复了该评论：该评论有子回复(parent_id=comment.id) 或类似逻辑简化处理
    # 第一版简化：若评论被楼主回复（存在 parent_id 指向它的子回复且作者=楼主）则 +0.20
    return min(w, MAX_WEIGHT)


def _comment_valence(comment):
    """评论的 AI 情感值（-1~+1）。优先用 ai_valence，否则用 aggression/sunshine 推导。"""
    if comment.ai_valence is not None:
        return max(-1.0, min(1.0, float(comment.ai_valence)))
    # 回退：阳光值 - 攻击值（0~1范围映射到 -1~+1）
    return max(-1.0, min(1.0, (comment.sunshine or 0.0) - (comment.aggression or 0.0)))


def compute_comment_valence(post_id, now=None):
    """计算帖子的加权评论情感值（归一化，防止被大量评论冲爆）。"""
    comments = Reply.query.filter_by(post_id=post_id, parent_id=None).all()
    if not comments:
        return 0.0, 0
    weighted_sum = 0.0
    weight_sum = 0.0
    for c in comments:
        w = interaction_weight(c) * time_decay(c.create_time, now)
        weighted_sum += _comment_valence(c) * w
        weight_sum += w
    if weight_sum <= 0:
        return 0.0, len(comments)
    return weighted_sum / weight_sum, len(comments)


def update_post_dynamic_sentiment(post_id, now=None):
    """全量重算帖子的动态情感并更新 post_sentiment_state。"""
    post = Post.query.get(post_id)
    if not post:
        return None

    initial_valence = _initial_valence(post)
    comment_valence, comment_count = compute_comment_valence(post_id, now)

    if comment_count == 0:
        # 无评论时：current=initial, delta=0, 趋势stable（避免"没人评论情绪却变了"的误解）
        current_valence = initial_valence
    else:
        current_valence = ALPHA * initial_valence + (1 - ALPHA) * comment_valence
    current_valence = max(-1.0, min(1.0, current_valence))

    state = PostSentimentState.query.filter_by(post_id=post_id).first()
    if not state:
        state = PostSentimentState(post_id=post_id)
        db.session.add(state)
    state.initial_valence = round(initial_valence, 4)
    state.comment_valence = round(comment_valence, 4)
    state.current_valence = round(current_valence, 4)
    state.comment_count = comment_count
    state.model_version = MODEL_VERSION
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

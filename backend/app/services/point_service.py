"""积分服务：统一处理积分变更，可复用、便于后续做成管理员可配置规则。

积分规则（开题报告 4.3 节）：
  - 发布求助帖        +5
  - 回复他人（有效）   +2
  - 回复被楼主采纳     +8
  - 回复获得点赞       +3
  - 帖子被回复         +3（楼主收到反馈）
"""
from datetime import datetime
import hashlib
import re
import unicodedata

from .. import db
from ..models.incentive import PointRecord
from ..models.user import User

# 积分规则表（后续可改为数据库配置，由管理员动态调整）
RULES = {
    "post": 5,          # 发帖
    "warm_reply": 1,  # 有效且相关的友善回复
    "reply": 2,         # 有效回复他人
    "adopted": 8,       # 回复被采纳
    "reply_liked": 3,   # 回复被点赞
    "post_replied": 3,  # 帖子被回复（楼主）
    "triple_hug": 2,    # 收到三连关怀
}

LEVEL_STEP = 20  # 每 20 分升一级


DAILY_LIMITS = {"warm_reply": 3, "post": 3, "reply": 8, "adopted": 3, "reply_liked": 5, "post_replied": 5}


def reward_text(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def rule_points(action: str) -> int:
    """读取管理端配置的积分规则；无配置时使用默认规则。"""
    from ..models import PointRule
    rule = db.session.get(PointRule, action)
    return rule.points if rule else RULES.get(action, 0)


def display_remark(remark: str) -> str:
    """积分明细展示文案：去掉内部追溯用的帖子编号（如“#290”）。

    数据库里的 remark 仍保留编号（发帖积分去重依赖它），只在展示层清洗，
    历史记录和新记录都立即不再显示编号。
    """
    text = remark or ""
    text = re.sub(r"^帖子\s*#\d+\s*收到回复$", "帖子收到回复", text)
    text = re.sub(r"\s*·\s*帖子\s*#\d+\s*$", "", text)
    text = re.sub(r"\s*#\d+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def add_points(user_id: int, action: str, remark: str = "", *, unique_source=None, daily_source=None) -> int:
    """给用户加分并记录。返回变动值（0 表示该 action 无积分或不生效）。"""
    points = rule_points(action)
    if points <= 0:
        return 0

    user = User.query.filter_by(id=user_id).populate_existing().with_for_update().first()
    if not user:
        return 0

    from ..models.incentive import RewardClaim
    day = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    if action in DAILY_LIMITS and len(PointRecord.query.with_entities(PointRecord.id).filter_by(
        user_id=user_id, action=action
    ).filter(PointRecord.create_time >= day).limit(DAILY_LIMITS[action]).with_for_update().all()) >= DAILY_LIMITS[action]:
        return 0
    identifiers = []
    if unique_source is not None:
        if not unique_source:
            return 0
        identifiers.append(f"points:{user_id}:{action}:text:{unique_source}")
    if daily_source is not None:
        identifiers.append(f"points:{user_id}:{action}:{day.date()}:{daily_source}")
    keys = [hashlib.sha256(identifier.encode("utf-8")).hexdigest() for identifier in identifiers]
    if any(db.session.get(RewardClaim, key, with_for_update=True) for key in keys):
        return 0
    db.session.add_all(RewardClaim(claim_key=key) for key in keys)
    user.points = (user.points or 0) + points
    user.level = max(user.level or 1, level_of(user.points))

    db.session.add(PointRecord(
        user_id=user_id,
        change=points,
        action=action,
        remark=remark,
    ))
    db.session.flush()
    return points


def level_of(points: int) -> int:
    return points // LEVEL_STEP + 1


def credit_once(uid, amount, action, remark, key):
    """Serialize grants with purchases and keep a permanent idempotency receipt."""
    from ..models.incentive import RewardClaim
    user = User.query.filter_by(id=uid).populate_existing().with_for_update().one()
    digest = hashlib.sha256(key.encode()).hexdigest()
    if db.session.get(RewardClaim, digest, with_for_update=True):
        return False
    db.session.add(RewardClaim(claim_key=digest))
    if amount:
        user.points = (user.points or 0) + amount
        user.level = max(user.level or 1, level_of(user.points))
        db.session.add(PointRecord(user_id=uid, change=amount, action=action, remark=remark))
    return True

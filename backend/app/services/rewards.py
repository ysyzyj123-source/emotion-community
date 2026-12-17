"""Catalog and independent balances for community rewards."""
from .. import db
from ..models import HelpCredit, RewardUnlock, User

CATALOG = {
    "points": (
        ("avatar_sprout", "avatar", "小芽", 15, "🌱"),
        ("avatar_otter", "avatar", "小水獭", 25, "🦦"),
        ("avatar_moon", "avatar", "月亮邮差", 40, "🌙"),
        ("frame_mint", "frame", "薄荷边框", 20, "◯"),
        ("frame_berry", "frame", "莓果边框", 35, "◯"),
        ("frame_gold", "frame", "暖金边框", 55, "◯"),
        ("bubble_sky", "bubble", "晴空气泡", 25, "你好"),
        ("bubble_peach", "bubble", "蜜桃气泡", 40, "你好"),
        ("bubble_lavender", "bubble", "晚风气泡", 55, "你好"),
        ("font_serif", "font", "书页宋体", 30, "好好说话"),
        ("font_round", "font", "圆体手记", 45, "好好说话"),
        ("font_mono", "font", "等宽印记", 60, "好好说话"),
    ),
    "help": (
        ("title_listener", "title", "耐心倾听者", 1, "耐心倾听者"),
        ("title_companion", "title", "温暖同行者", 3, "温暖同行者"),
        ("title_bridge", "title", "校园互助桥", 6, "校园互助桥"),
    ),
}

ITEMS = {item[0]: item for entries in CATALOG.values() for item in entries}


def pair_key(first, second):
    return ":".join(map(str, sorted((first, second))))


def grant_help(giver, recipient):
    if giver == recipient:
        return False
    User.query.filter(User.id.in_((giver, recipient))).order_by(User.id).with_for_update().all()
    pair = pair_key(giver, recipient)
    if db.session.get(HelpCredit, pair, with_for_update=True):
        return False
    db.session.add(HelpCredit(pair_key=pair, recipient_id=recipient))
    return True


def gallery(user, currency, *, for_update=False):
    query = RewardUnlock.query.filter_by(user_id=user.id, currency=currency)
    if for_update:
        query = query.populate_existing().with_for_update()
    owned = {row.item: row for row in query}
    earned = None
    balance = user.points or 0
    if currency == "help":
        credits = HelpCredit.query.filter_by(recipient_id=user.id)
        earned = len(credits.with_for_update().all()) if for_update else credits.count()
        balance = max(0, earned - sum(row.cost for row in owned.values()))
    return {
        "balance": balance,
        "earned": earned,
        "items": [
            dict(id=id_, kind=kind, name=name, cost=cost, preview=preview,
                 owned=id_ in owned, equipped=bool(id_ in owned and owned[id_].equipped))
            for id_, kind, name, cost, preview in CATALOG[currency]
        ],
    }


def appearance_for(user_ids):
    appearances = {}
    for unlock in RewardUnlock.query.filter(RewardUnlock.user_id.in_(user_ids), RewardUnlock.equipped.is_(True)):
        entry = ITEMS.get(unlock.item)
        if entry:
            id_, kind, name, _, preview = entry
            appearances.setdefault(unlock.user_id, {})[kind] = dict(id=id_, name=name, preview=preview)
    return appearances

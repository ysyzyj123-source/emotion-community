"""只向教师提示待核实的证据，不修改原始预测或自动下调预警。"""
import re

# 仅用于分诊队列，不作为诊断或风险等级标签。
DISTRESS = ("绝望", "撑不住", "熬不下去", "快崩溃", "没有希望", "毫无意义",
            "不想见人", "活着没意思", "不想出门", "提不起劲", "好痛苦", "没动力",
            "学不进去", "什么都不想做", "一直哭", "睡不着", "吃不下", "不想上课")
DURATION = ("连续", "好几天", "一周", "两个星期", "几周", "每天", "一个月", "很久", "一直")
IMPLICIT = ("自伤冲动", "无法保证自己的安全", "没法保证自己的安全", "一个人很不安全",
            "怕自己会出事", "控制不住了", "结束生命", "不再醒来", "安全度过今晚",
            "不想再醒", "不想醒来", "再也不醒", "离开这个世界", "想永远消失",
            "活着没意思", "活着还有什么意义", "不知道还能坚持多久", "怕自己会做傻事",
            "没有我会更好", "没有我更好", "最后一次跟大家告别", "不想活", "想死",
            "伤害自己", "不想再活", "撑不下去", "熬不下去", "没人会在意我消失")


def reason(text, result):
    if result.get("emergency") in ("关注", "紧急"):
        return None
    text = re.sub(r"\s+", "", text)
    if any(p in text for p in IMPLICIT) or result.get("risk_keyword_hit"):
        return "出现需要核实的表达，请结合否定、转述和上下文判断"
    signals = sum(p in text for p in DISTRESS)
    if signals >= 2 or (signals and any(p in text for p in DURATION)):
        return "存在持续困扰或多项困扰描述"
    if result.get("risk_recheck_result") in ("关注", "紧急"):
        return "复核和基础模型判断不一致"
    probs = result.get("emergency_probs") or {}
    if probs.get("紧急", 0) >= .25 or probs.get("关注", 0) >= .30:
        return "风险分数接近预警阈值"
    return None


def queue_review(post_id, text, result, reply_id=None, *, reuse_pending=False):
    from .. import db
    from ..models import WarningRecord
    why = reason(text, result)
    level = result.get("emergency")
    if why is None and level not in ("关注", "紧急"):
        return False
    if reuse_pending and WarningRecord.query.filter_by(
        post_id=post_id, reply_id=reply_id, emergency=level, review_reason=why
    ).filter(WarningRecord.status.in_(("pending", "following"))).first():
        return False
    db.session.add(WarningRecord(post_id=post_id, reply_id=reply_id, emergency=level,
                                 review_reason=why, status="pending"))
    return why is None

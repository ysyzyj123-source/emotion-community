"""心理辅导老师：AI 风险工作台。
功能：预警列表(含AI证据) + 预警详情(完整AI解释) + 状态更新(待处理/跟进中/已处理+备注) + 顶部统计。
"""
from datetime import datetime

from ..utils.time_util import format_beijing
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required

from .. import db
from ..models import WarningRecord, Post, Teacher, SentimentResult, TopicResult
from ..models.warning import WarningEvent
from ..utils.auth_util import current_identity
from ..services.taxonomy import display_label

warning_bp = Blueprint("warning", __name__)

STATUS = {"pending", "following", "resolved"}


def _ok(data=None, msg="success", code=0):
    return jsonify({"code": code, "msg": msg, "data": data}), 200


def _fail(msg, code=1, http=400):
    return jsonify({"code": code, "msg": msg}), http


def _require_teacher():
    """校验当前用户是心理辅导老师。返回 teacher_id。"""
    role, uid = current_identity()
    return uid if role == "teacher" else None


def _visible_warnings():
    return WarningRecord.query.filter(
        WarningRecord.post_id.in_(db.select(Post.id).where(Post.status.in_((0, 1))))
    )


def _get_post_risk(post_id):
    """取帖子的 BERT 风险结果 + Topic 结果。"""
    senti = SentimentResult.query.filter_by(target_id=post_id, target_type="post").first()
    topic = TopicResult.query.filter_by(post_id=post_id).first()
    post = Post.query.get(post_id)
    risk = {}
    if senti:
        risk = {
            "sentiment": senti.sentiment,
            "emergency": senti.emergency,
            "score": senti.score,
            "valence": senti.valence,
        }
    if post:
        risk["sentiment_confidence"] = post.sentiment_conf
        risk["emergency_level"] = post.emergency_level
        risk["emergency_confidence"] = post.emergency_conf
        risk["risk_keyword_hit"] = post.risk_keyword_hit
        risk["model_version"] = post.model_version
    # 风险复核审计字段（Risk Recheck 层，教师可解释"为什么被预警"）
    from ..models import RiskRecheckRecord
    rr = RiskRecheckRecord.query.filter_by(post_id=post_id).first()
    if rr:
        risk["final_emergency"] = rr.final_emergency
        risk["decision_source"] = rr.decision_source
        risk["risk_recheck_triggered"] = rr.risk_recheck_triggered
        risk["risk_recheck_result"] = rr.risk_recheck_result
        risk["risk_recheck_confidence"] = rr.risk_recheck_confidence
        risk["bert_emergency"] = rr.bert_emergency
        risk["reason"] = rr.reason
        risk["llm_evidence"] = rr.llm_evidence
    t = {}
    if topic:
        t = {
            "final_category": topic.topic_label,
            "display_category": display_label(topic.topic_label),
            "final_score": topic.final_score,
            "semantic_category": topic.semantic_category,
            "lda_category": topic.lda_category,
            "rule_category": topic.rule_category,
            "decision_source": topic.decision_source,
            "model_version": topic.model_version,
        }
    return risk, t


def _post_dynamic_sentiment(post_id):
    """帖子动态情感（initial/current/comment/trend）。"""
    from ..models import PostSentimentState
    state = PostSentimentState.query.filter_by(post_id=post_id).first()
    if not state:
        return None
    from ..services.dynamic_sentiment import live_discussion, MODEL_VERSION
    mean, current, count = live_discussion(db.session.get(Post, post_id), state.initial_valence)
    delta = current - state.initial_valence
    trend = "improved" if delta >= 0.15 else ("worsened" if delta <= -0.15 else "stable")
    return {
        "initial_valence": state.initial_valence,
        "comment_valence": round(mean, 4),
        "current_valence": round(current, 4),
        "comment_count": count,
        "delta": round(delta, 4),
        "trend": trend,
        "model_version": MODEL_VERSION,
    }


def _warning_source(w, post):
    if w.reply_id is None:
        return post.content if post else "", _get_post_risk(w.post_id)[0]
    from ..models import Reply
    reply = db.session.get(Reply, w.reply_id)
    return (reply.content if reply else "（原回复已删除）"), {
        "sentiment": reply.ai_sentiment if reply else None,
        "valence": reply.ai_valence * 10 if reply and reply.ai_valence is not None else None,
        "model_version": reply.ai_model_version if reply else None,
        "emergency": w.emergency, "final_emergency": w.emergency,
        "emergency_level": {"关注": 1, "紧急": 2}.get(w.emergency),
    }


@warning_bp.get("/list")
@jwt_required()
def list_warnings():
    """预警列表：urgent > attention > 时间倒序；含 AI 证据摘要。"""
    teacher_id = _require_teacher()
    if not teacher_id:
        return _fail("仅心理辅导老师可访问预警工作台", http=403)

    status = request.args.get("status")
    query = _visible_warnings()
    if status == "review":
        query = query.filter(WarningRecord.review_reason.isnot(None), WarningRecord.status != "resolved")
    if status in STATUS:
        query = query.filter(WarningRecord.status == status)

    warnings = query.all()
    # urgent > attention > 时间倒序
    emg_rank = {"紧急": 0, "关注": 1, "正常": 2}
    warnings.sort(key=lambda w: (w.status == "resolved",
                                 emg_rank.get(w.review_outcome or w.emergency, 3), -w.id))

    items = []
    for w in warnings:
        post = Post.query.get(w.post_id)
        content, risk = _warning_source(w, post)
        items.append({
            "id": w.id, "review_reason": w.review_reason, "review_outcome": w.review_outcome,
            "post_id": w.post_id,
            "content": content[:60], "reply_id": w.reply_id,
            "sentiment": risk.get("sentiment"),
            "emergency": risk.get("final_emergency") or risk.get("emergency"),
            "emergency_level": risk.get("emergency_level"),
            "emergency_confidence": risk.get("emergency_confidence"),
            "topic_label": display_label(post.category_label) if post else None,
            "final_emergency": risk.get("final_emergency"),
            "decision_source": risk.get("decision_source"),
            "risk_recheck_triggered": risk.get("risk_recheck_triggered"),
            "risk_recheck_result": risk.get("risk_recheck_result"),
            "reason": risk.get("reason"),
            "status": w.status,
            "create_time": format_beijing(w.create_time),
        })
    return _ok({"items": items})


@warning_bp.get("/stats")
@jwt_required()
def stats():
    """顶部统计：今日总预警、pending/following/resolved。"""
    teacher_id = _require_teacher()
    if not teacher_id:
        return _fail("仅心理辅导老师可访问", http=403)

    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today = _visible_warnings().filter(WarningRecord.create_time >= today_start).count()
    return _ok({
        "today": today,
        "review": _visible_warnings().filter(WarningRecord.review_reason.isnot(None),
                                             WarningRecord.status != "resolved").count(),
        "pending": _visible_warnings().filter_by(status="pending").count(),
        "following": _visible_warnings().filter_by(status="following").count(),
        "resolved": _visible_warnings().filter_by(status="resolved").count(),
        "total": _visible_warnings().count(),
    })


@warning_bp.get("/<int:warning_id>")
@jwt_required()
def get_warning(warning_id):
    """预警详情：完整 AI 证据（BERT 风险 + Topic + 处理状态）。"""
    teacher_id = _require_teacher()
    if not teacher_id:
        return _fail("仅心理辅导老师可访问", http=403)

    w = _visible_warnings().filter_by(id=warning_id).first()
    if not w:
        return _fail("预警记录不存在", http=404)

    post = Post.query.get(w.post_id)
    risk, topic = _get_post_risk(w.post_id)

    source_content = post.content if post else ""
    if w.reply_id is not None:
        source_content, risk = _warning_source(w, post)
    from ..models import Reply
    replies = Reply.query.filter_by(post_id=w.post_id).order_by(Reply.create_time.asc()).all()

    return _ok({
        "review_reason": w.review_reason,
        "review_outcome": w.review_outcome,
        "history": [{"status": e.status, "outcome": e.outcome, "remark": e.remark,
                     "teacher_id": e.teacher_id, "time": e.created_at.isoformat()+"Z"}
                    for e in WarningEvent.query.filter_by(warning_id=w.id).order_by(WarningEvent.id.desc())],
        "warning_id": w.id, "reply_id": w.reply_id, "source_content": source_content,
        "post": {
            "id": post.id if post else None,
            "title": post.title if post else "",
            "content": post.content if post else "",
            "create_time": format_beijing(post.create_time) if post else None,
        },
        "risk": risk,
        "topic": topic,
        "dynamic_sentiment": _post_dynamic_sentiment(w.post_id),
        "handling": {
            "status": w.status,
            "handled_by": w.handled_by,
            "handled_at": format_beijing(w.handled_at),
            "handle_remark": w.handle_remark,
        },
        "replies": [{"content": r.content} for r in replies],
        "discussion_evidence": [
            dict(content=r.content, time=format_beijing(r.create_time),
                 owner=r.user_id == post.user_id, flagged=r.result == "攻击")
            for r in replies if post and not r.hidden and r.content
        ] if w.review_reason and "疑似攻击回应" in w.review_reason else [],
        "owner_progress": post.progress_text if post and w.review_reason and "疑似攻击回应" in w.review_reason else None,
        "create_time": format_beijing(w.create_time),
    })


@warning_bp.put("/<int:warning_id>/status")
@jwt_required()
def update_warning_status(warning_id):
    """更新处理状态 + 备注。"""
    teacher_id = _require_teacher()
    if not teacher_id:
        return _fail("仅心理辅导老师可访问", http=403)

    data = request.get_json() or {}
    status = data.get("status")
    remark = data.get("handle_remark", "")

    if status not in STATUS:
        return _fail("invalid status", http=400)

    w = _visible_warnings().filter_by(id=warning_id).first()
    if not w:
        return _fail("预警记录不存在", http=404)

    outcome = data.get("review_outcome", w.review_outcome) or None
    if outcome not in (None, "正常", "关注", "紧急"):
        return _fail("请选择有效的人工判断")
    if w.review_reason and status == "resolved" and not outcome:
        return _fail("完成复核前请选择人工判断")
    if not isinstance(remark, str) or len(remark)>4000:
        return _fail("备注最长 4000 字")
    if w.handled_at and not WarningEvent.query.filter_by(warning_id=w.id).first() and w.handled_by:
        db.session.add(WarningEvent(warning_id=w.id, teacher_id=w.handled_by, status=w.status,
                                    outcome=w.review_outcome, remark=w.handle_remark, created_at=w.handled_at))
    db.session.add(WarningEvent(warning_id=w.id, teacher_id=teacher_id, status=status,
                                outcome=outcome, remark=remark.strip()))
    w.review_outcome = outcome
    w.status = status
    w.handled_by = teacher_id
    w.handle_remark = remark
    w.handled_at = datetime.utcnow()

    db.session.commit()
    return _ok({"warning_id": w.id, "status": w.status}, "updated")


@warning_bp.post("/<int:warning_id>/feedback")
@jwt_required()
def submit_feedback(warning_id):
    """教师 AI 判断纠错：保存模型反馈（预测值从数据库读取，不信任前端）。"""
    teacher_id = _require_teacher()
    if not teacher_id:
        return _fail("仅心理辅导老师可访问", http=403)

    w = _visible_warnings().filter_by(id=warning_id).first()
    if not w:
        return _fail("预警记录不存在", http=404)

    data = request.get_json() or {}
    sentiment_correct = data.get("sentiment_correct")
    emergency_correct = data.get("emergency_correct")
    topic_correct = data.get("topic_correct")
    actual_sentiment = data.get("actual_sentiment")
    actual_emergency = data.get("actual_emergency")
    actual_topic = data.get("actual_topic")
    remark = data.get("remark", "")

    # 校验：标错时必须给真实标签
    if sentiment_correct is False and not actual_sentiment:
        return _fail("请选择正确的情感标签")
    if emergency_correct is False and not actual_emergency:
        return _fail("请选择正确的风险等级")
    if topic_correct is False and not actual_topic:
        return _fail("请选择正确的板块")

    # 从数据库读预测值（不信任前端）
    if w.reply_id is not None:
        return _fail("回复预警请使用跟进备注，不能作为原帖纠错样本")
    from ..models import ModelFeedback
    risk, topic = _get_post_risk(w.post_id)
    fb = ModelFeedback(
        post_id=w.post_id,
        warning_id=w.id,
        model_version=risk.get("model_version") or topic.get("model_version"),
        pred_sentiment=risk.get("sentiment"),
        pred_emergency=str(risk.get("emergency_level", "")) if risk.get("emergency_level") is not None else risk.get("emergency"),
        pred_topic=topic.get("final_category"),
        pred_confidence=risk.get("emergency_confidence"),
        sentiment_correct=sentiment_correct,
        emergency_correct=emergency_correct,
        topic_correct=topic_correct,
        actual_sentiment=actual_sentiment,
        actual_emergency=actual_emergency,
        actual_topic=actual_topic,
        reviewer_id=teacher_id,
        remark=remark,
    )
    db.session.add(fb)
    db.session.commit()
    return _ok({"feedback_id": fb.id}, "已提交 AI 反馈", code=0)


@warning_bp.get("/<int:warning_id>/feedback")
@jwt_required()
def get_feedback(warning_id):
    """读取某预警的 AI 反馈记录。"""
    teacher_id = _require_teacher()
    if not teacher_id:
        return _fail("仅心理辅导老师可访问", http=403)

    from ..models import ModelFeedback
    if not _visible_warnings().filter_by(id=warning_id).first():
        return _fail("预警记录不存在", http=404)
    items = ModelFeedback.query.filter_by(warning_id=warning_id)\
        .order_by(ModelFeedback.review_time.desc()).all()
    return _ok({"items": [{
        "id": f.id,
        "pred_sentiment": f.pred_sentiment,
        "pred_emergency": f.pred_emergency,
        "pred_topic": f.pred_topic,
        "sentiment_correct": f.sentiment_correct,
        "emergency_correct": f.emergency_correct,
        "topic_correct": f.topic_correct,
        "actual_sentiment": f.actual_sentiment,
        "actual_emergency": f.actual_emergency,
        "actual_topic": f.actual_topic,
        "remark": f.remark,
        "review_time": format_beijing(f.review_time),
    } for f in items]})


@warning_bp.get("/feedback/errors")
@jwt_required()
def feedback_errors():
    """错误样本统计：AI 误判总数、情感/风险/Topic 各自误判数。"""
    teacher_id = _require_teacher()
    if not teacher_id:
        return _fail("仅心理辅导老师可访问", http=403)

    from ..models import ModelFeedback
    items = ModelFeedback.query.all()
    total = len(items)
    sent_err = sum(1 for f in items if f.sentiment_correct is False)
    emg_err = sum(1 for f in items if f.emergency_correct is False)
    topic_err = sum(1 for f in items if f.topic_correct is False)
    return _ok({
        "total_feedback": total,
        "sentiment_errors": sent_err,
        "emergency_errors": emg_err,
        "topic_errors": topic_err,
    })


# ============ 趋势分析（7/30 天） ============
from sqlalchemy import func
from ..models import SentimentResult, TopicResult


def _get_days():
    days = request.args.get("days", 7, type=int)
    if days not in (7, 30):
        days = 7
    return days


@warning_bp.get("/trend/risk")
@jwt_required()
def trend_risk():
    """风险趋势：每天 normal/attention/urgent 数量。"""
    if not _require_teacher():
        return _fail("仅老师可访问", http=403)
    days = _get_days()
    from datetime import timedelta
    since = datetime.utcnow() - timedelta(days=days)
    rows = db.session.query(
        func.date(SentimentResult.create_time).label("day"),
        SentimentResult.emergency,
        func.count().label("cnt")
    ).filter(SentimentResult.target_type.in_(("post","reply")),
             SentimentResult.create_time >= since)\
     .group_by("day", SentimentResult.emergency).all()
    # 组织为 [{date, normal, attention, urgent}]
    data = {}
    for day, emg, cnt in rows:
        d = day.strftime("%Y-%m-%d") if hasattr(day, 'strftime') else str(day)
        data.setdefault(d, {"date": d, "normal": 0, "attention": 0, "urgent": 0})
        key = {"正常": "normal", "关注": "attention", "紧急": "urgent"}.get(emg)
        if key:
            data[d][key] = cnt
    return _ok({"days": days, "items": sorted(data.values(), key=lambda x: x["date"])})


@warning_bp.get("/trend/topic")
@jwt_required()
def trend_topic():
    """Topic 趋势：每天各 topic 数量（前端取 Top5）。"""
    if not _require_teacher():
        return _fail("仅老师可访问", http=403)
    days = _get_days()
    from datetime import timedelta
    since = datetime.utcnow() - timedelta(days=days)
    rows = db.session.query(
        func.date(TopicResult.create_time).label("day"),
        TopicResult.topic_label,
        func.count().label("cnt")
    ).filter(TopicResult.create_time >= since)\
     .group_by("day", TopicResult.topic_label).all()
    items = [{"date": (d.strftime("%Y-%m-%d") if hasattr(d, 'strftime') else str(d)),
              "topic": display_label(t), "count": c} for d, t, c in rows]
    return _ok({"days": days, "items": items})


@warning_bp.get("/trend/high-risk-topic")
@jwt_required()
def high_risk_topic():
    """高风险 Topic 排行：按 post join，统计各 topic 的 attention/urgent/high_risk_total。"""
    if not _require_teacher():
        return _fail("仅老师可访问", http=403)
    days = _get_days()
    from datetime import timedelta
    since = datetime.utcnow() - timedelta(days=days)
    rows = db.session.query(
        TopicResult.topic_label,
        func.count().label("cnt"),
        func.sum(db.case((SentimentResult.emergency == "关注", 1), else_=0)).label("att"),
        func.sum(db.case((SentimentResult.emergency == "紧急", 1), else_=0)).label("urg"),
    ).join(TopicResult, TopicResult.post_id == SentimentResult.target_id)\
     .filter(SentimentResult.target_type == "post",
             SentimentResult.create_time >= since)\
     .group_by(TopicResult.topic_label).all()
    items = [{
        "topic": display_label(t),
        "attention": int(att or 0),
        "urgent": int(urg or 0),
        "high_risk_total": int(att or 0) + int(urg or 0),
    } for t, cnt, att, urg in rows]
    items.sort(key=lambda x: -x["high_risk_total"])
    return _ok({"days": days, "items": items})


@warning_bp.get("/trend/summary")
@jwt_required()
def trend_summary():
    """顶部统计：帖子数/attention/urgent/高风险比例/热点 topic。"""
    if not _require_teacher():
        return _fail("仅老师可访问", http=403)
    days = _get_days()
    from datetime import timedelta
    since = datetime.utcnow() - timedelta(days=days)
    # 帖子情感（全部发帖）
    sent_rows = db.session.query(
        SentimentResult.emergency, func.count()
    ).filter(SentimentResult.target_type.in_(("post","reply")),
             SentimentResult.create_time >= since)\
     .group_by(SentimentResult.emergency).all()
    emg_map = {e: c for e, c in sent_rows}
    total = sum(emg_map.values())
    replies = SentimentResult.query.filter(SentimentResult.target_type=="reply",
                                           SentimentResult.create_time>=since).count()
    reviewed = WarningRecord.query.filter(WarningRecord.handled_at>=since).count()
    posts = total - replies
    attention = emg_map.get("关注", 0)
    urgent = emg_map.get("紧急", 0)
    high_risk = attention + urgent
    # 热点 topic（按帖子数）
    top_rows = db.session.query(
        TopicResult.topic_label, func.count()
    ).filter(TopicResult.create_time >= since)\
     .group_by(TopicResult.topic_label)\
     .order_by(func.count().desc()).all()
    top_topic = top_rows[0][0] if top_rows else None
    # 高风险 topic（attention+urgent 最多）
    hr_rows = db.session.query(
        TopicResult.topic_label,
        func.sum(db.case((SentimentResult.emergency.in_(["关注", "紧急"]), 1), else_=0))
    ).join(TopicResult, TopicResult.post_id == SentimentResult.target_id)\
     .filter(SentimentResult.target_type == "post",
             SentimentResult.create_time >= since)\
     .group_by(TopicResult.topic_label)\
     .order_by(func.sum(db.case((SentimentResult.emergency.in_(["关注", "紧急"]), 1), else_=0)).desc()).all()
    top_risk_topic = hr_rows[0][0] if hr_rows else None
    return _ok({
        "days": days,
        "posts": posts, "replies": replies, "reviewed": reviewed,
        "attention": attention,
        "urgent": urgent,
        "high_risk_rate": round(high_risk / total, 4) if total else 0.0,
        "top_topic": display_label(top_topic),
        "top_risk_topic": display_label(top_risk_topic),
    })

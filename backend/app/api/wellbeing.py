"""Student-only wellbeing endpoints. Never publish private text or create risk/point records."""
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from .. import db
from ..models import User, Post, Reply, Inbox, MoodDay, FutureLetter, AnonymousHug, WarmFavorite
from ..utils.auth_util import current_identity
from ..services.ml_service import analyze_sentiment

wellbeing_bp = Blueprint("wellbeing", __name__)
WEATHERS = ("sunny", "partly", "cloudy", "rain", "storm")
HUGS = ("hug", "listen", "encourage")


def today():
    return datetime.now(timezone(timedelta(hours=8))).date()


def ok(data=None):
    return jsonify(code=0, msg="success", data=data)


def fail(msg, status=400):
    return jsonify(code=1, msg=msg), status


def student(fn):
    @wraps(fn)
    @jwt_required()
    def wrapper(*args, **kwargs):
        role, uid = current_identity()
        if role != "student":
            return fail("仅学生可访问", 403)
        return fn(uid, *args, **kwargs)
    return wrapper


def body():
    value = request.get_json(silent=True)
    return value if isinstance(value, dict) else {}


def parse_day(value):
    try:
        d = date.fromisoformat(value)
        return d if d.isoformat() == value else None
    except (TypeError, ValueError):
        return None


def lock_owner(uid):
    User.query.filter_by(id=uid).with_for_update().one()


def serialize_day(row):
    return dict(day=row.day.isoformat(), weather=row.weather, diary=row.diary, ai_label=row.ai_label)


@wellbeing_bp.get("/moods")
@student
def moods(uid):
    end = parse_day(request.args.get("end", today().isoformat()))
    start = parse_day(request.args.get("start", (today()-timedelta(days=30)).isoformat()))
    if not start or not end or start > end or (end-start).days > 366:
        return fail("无效的日期范围")
    rows = MoodDay.query.filter(MoodDay.user_id == uid, MoodDay.day.between(start, end)).order_by(MoodDay.day).all()
    return ok(dict(items=[serialize_day(r) for r in rows], today=today().isoformat()))


@wellbeing_bp.route("/moods/<day>", methods=["PUT", "DELETE"])
@student
def save_mood(uid, day):
    d = parse_day(day)
    if not d or d > today():
        return fail("请选择今天或过去的日期")
    data = body()
    if request.method == "DELETE":
        data = {"diary": None}
    if not any(k in data for k in ("weather", "diary")):
        return fail("请选择要更新的记录")
    if "weather" in data and data["weather"] is not None and data["weather"] not in WEATHERS:
        return fail("请选择有效的心情天气")
    if "diary" in data and data["diary"] is not None and (not isinstance(data["diary"], str) or len(data["diary"]) > 5000):
        return fail("树洞内容最多 5000 字")
    # Explicit opt-in, only local existing inference service. No post/analysis/warning table writes.
    label = None
    if data.get("analyze") is True and isinstance(data.get("diary"), str) and data["diary"].strip():
        result = analyze_sentiment(data["diary"])
        if result.get("sentiment") in ("正向", "中性", "负向"):
            label = result["sentiment"]
    lock_owner(uid)
    row = MoodDay.query.filter_by(user_id=uid, day=d).with_for_update().first()
    if not row:
        row = MoodDay(user_id=uid, day=d)
        db.session.add(row)
    if "weather" in data:
        row.weather = data["weather"]
    if "diary" in data:
        row.diary = (data["diary"] or "").strip() or None
        row.ai_label = label
    result = serialize_day(row)
    if not row.weather and not row.diary:
        if row in db.session.new:
            db.session.expunge(row)
        else:
            db.session.delete(row)
    db.session.commit()
    return ok(result)


def deliver_due_letters(uid):
    """Lazy delivery on mailbox/unread polling; owner lock prevents duplicate notices."""
    due = FutureLetter.query.filter_by(user_id=uid, notified=False).filter(FutureLetter.open_day <= today()).first()
    if not due:
        return
    lock_owner(uid)
    rows = FutureLetter.query.filter_by(user_id=uid, notified=False).filter(
        FutureLetter.open_day <= today()).populate_existing().with_for_update().all()
    for row in rows:
        row.notified = True
        db.session.add(Inbox(user_id=uid, kind="future_letter", content="你写给未来自己的信已经可以开启了"))
    db.session.commit()


@wellbeing_bp.route("/letters", methods=["GET", "POST"])
@student
def letters(uid):
    if request.method == "GET":
        deliver_due_letters(uid)
        rows = FutureLetter.query.filter_by(user_id=uid).order_by(FutureLetter.open_day, FutureLetter.id).all()
        return ok(dict(items=[dict(id=r.id, open_day=r.open_day.isoformat(), opened=r.open_day <= today(),
                                    title=r.title if r.open_day <= today() else None,
                                    content=r.content if r.open_day <= today() else None) for r in rows]))
    data = body()
    d, title, content = parse_day(data.get("open_day")), data.get("title"), data.get("content")
    if not d or d <= today() or not isinstance(title, str) or not 1 <= len(title.strip()) <= 100 or not isinstance(content, str) or not 1 <= len(content.strip()) <= 5000:
        return fail("请选择未来日期，填写标题（100 字以内）和正文（5000 字以内）")
    row = FutureLetter(user_id=uid, open_day=d, title=title.strip(), content=content.strip())
    db.session.add(row)
    db.session.commit()
    return ok(dict(id=row.id))


@wellbeing_bp.delete("/letters/<int:letter_id>")
@student
def delete_letter(uid, letter_id):
    row = FutureLetter.query.filter_by(id=letter_id, user_id=uid).with_for_update().first()
    if not row:
        return fail("信件不存在", 404)
    db.session.delete(row)
    db.session.commit()
    return ok()


@wellbeing_bp.route("/hugs/<int:post_id>", methods=["GET", "PUT", "DELETE"])
@student
def hugs(uid, post_id):
    query = Post.query.filter_by(id=post_id, status=1)
    post = query.first() if request.method == "GET" else query.with_for_update().first()
    if not post:
        return fail("帖子不可用", 404)
    if request.method != "GET":
        if post.user_id == uid:
            return fail("不能向自己的帖子发送拥抱", 403)
        kind = body().get("kind") if request.method == "PUT" else None
        if request.method == "PUT" and kind not in (*HUGS, "triple"):
            return fail("无效的互动类型")
        row = AnonymousHug.query.filter_by(user_id=uid, post_id=post_id).with_for_update().first()
        if row and row.kind == "triple":
            # 三连一经送出不可撤销、不可改选；重复提交 triple 幂等返回。
            if request.method == "DELETE":
                return fail("三连关怀已送出，不可取消", 409)
            if kind != "triple":
                return fail("三连关怀已送出，不可更改", 409)
        else:
            if kind == "triple":
                from ..services.point_service import credit_once, rule_points
                credit_once(post.user_id, rule_points("triple_hug"), "triple_hug", f"收到三连关怀 #{post_id}",
                            f"triple:{post_id}:{uid}")
            if row:
                row.kind = kind
            elif kind:
                db.session.add(AnonymousHug(user_id=uid, post_id=post_id, kind=kind))
                db.session.add(Inbox(user_id=post.user_id, post_id=post_id, kind="hug", content="有同学向你送来一份匿名关怀"))
            db.session.commit()
    row = db.session.get(AnonymousHug, (uid, post_id))
    counts = dict(db.session.query(AnonymousHug.kind, db.func.count()).filter(
        AnonymousHug.post_id == post_id, AnonymousHug.kind.isnot(None)).group_by(AnonymousHug.kind).all())
    return ok(dict(mine=row.kind if row else None, counts={k: counts.get(k, 0) + counts.get("triple", 0) for k in HUGS}))


@wellbeing_bp.get("/favorites")
@student
def favorites(uid):
    rows = db.session.query(WarmFavorite, Reply, Post).join(Reply, Reply.id == WarmFavorite.reply_id).join(
        Post, Post.id == Reply.post_id).filter(WarmFavorite.user_id == uid).order_by(WarmFavorite.created.desc()).all()
    return ok(dict(items=[dict(reply_id=r.id, folder=f.folder, post_id=p.id if p.status == 1 and not r.hidden else None,
                               content=r.content if p.status == 1 and not r.hidden else None,
                               title=p.title if p.status == 1 and not r.hidden else "原评论已不可用") for f,r,p in rows]))


@wellbeing_bp.route("/favorites/<int:reply_id>", methods=["PUT", "DELETE"])
@student
def favorite(uid, reply_id):
    lock_owner(uid)
    row = WarmFavorite.query.filter_by(user_id=uid, reply_id=reply_id).with_for_update().first()
    if request.method == "DELETE":
        if row:
            db.session.delete(row)
    else:
        folder = body().get("folder", "未分类")
        if not isinstance(folder, str) or not 1 <= len(folder.strip()) <= 32:
            return fail("分类名称须为 1–32 字")
        reply = Reply.query.join(Post, Post.id == Reply.post_id).filter(
            Reply.id == reply_id, Reply.hidden.isnot(True), Post.status == 1).first()
        if not reply:
            return fail("评论不可用", 404)
        if row:
            row.folder = folder.strip()
        else:
            db.session.add(WarmFavorite(user_id=uid, reply_id=reply_id, folder=folder.strip()))
    db.session.commit()
    return ok()

"""管理员路由：用户状态、帖子上下架、积分规则与系统统计。"""
import threading
from io import BytesIO

from ..utils.time_util import format_beijing
from flask import Blueprint, jsonify, request, current_app, send_file
from flask_jwt_extended import jwt_required
from sqlalchemy import or_

from .. import db
from ..models import Admin, Reply, AdminLog, PointRule, User, Post, Category, WarningRecord, Report, Feedback
from ..models.media import CommunityMedia
from ..services.community_media import media_map, post_media_map
from ..services.ml_service import reindex_search_async
from ..services.point_service import RULES, LEVEL_STEP
from ..utils.auth_util import current_identity
from ..services.taxonomy import display_label

admin_bp = Blueprint("admin", __name__)


@admin_bp.before_request
@jwt_required()
def require_admin():
    role, _ = current_identity()
    if role != "admin":
        return jsonify({"code": 1, "msg": "仅管理员可访问"}), 403


def _ok(data=None, msg="success"):
    return jsonify({"code": 0, "msg": msg, "data": data}), 200


def _fail(msg, http=400):
    return jsonify({"code": 1, "msg": msg}), http


@admin_bp.get('/manage/models')
def model_overview():
    import json
    from pathlib import Path
    from urllib.parse import urlsplit
    from concurrent.futures import ThreadPoolExecutor
    import requests

    def fetch(item):
        name, url = item
        row = dict(name=name, online=False)
        try:
            address = urlsplit(url or '')
            if address.hostname not in ('localhost','127.0.0.1') or address.scheme != 'http':
                return row
            with requests.Session() as client:
                client.trust_env = False
                res = client.get('http://127.0.0.1:%d/internal/metrics' % address.port,
                                 timeout=.7, allow_redirects=False)
                if res.status_code == 200:
                    info = res.json()
                    if isinstance(info.get('version'),str):
                        row.update(online=True, **{k:info.get(k) for k in ('version','mean_ms','rss_mb','samples')})
        except (requests.RequestException, ValueError, TypeError, AttributeError):
            pass
        return row

    services = [(name,current_app.config.get('ML_'+key+'_URL')) for name,key in
                [('情感与风险','SENTIMENT'),('话题分类','TOPIC'),('回复友善度','REPLY'),('语义检索','SEARCH')]]
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(fetch,services))
    if request.args.get('live') == '1':
        return _ok(dict(services=rows))
    report = Path(__file__).with_name('model_eval.json')
    return _ok(dict(services=rows, evaluation=json.loads(report.read_text(encoding='utf8')),
                    history=json.loads(report.with_name('model_history.json').read_text(encoding='utf8'))))


_check_lock = threading.Lock()


@admin_bp.get('/models/integrity')
def verify_frozen():
    import hashlib, json
    from pathlib import Path
    if not _check_lock.acquire(blocking=False):
        return _fail('校验进行中，请稍后重试',409)
    try:
        root = Path(__file__).resolve().parents[3]
        manifest = json.loads((root/'docs/model-freeze-20261220.json').read_text(encoding='utf8'))
        changed = []
        for name,digest in manifest.items():
            try:
                with (root/name).open('rb') as stream:
                    if hashlib.file_digest(stream,'sha256').hexdigest() != digest:
                        changed.append(name)
            except OSError:
                changed.append(name)
        return _ok(dict(total=len(manifest),changed=changed))
    finally:
        _check_lock.release()


@admin_bp.get('/models/feedback')
def model_feedback_log():
    from ..models.analysis import ModelFeedback
    page=max(1,request.args.get('page',1,type=int))
    query=ModelFeedback.query.order_by(ModelFeedback.review_time.desc(),ModelFeedback.id.desc())
    fields=('pred_sentiment','actual_sentiment','pred_emergency','actual_emergency','pred_topic','actual_topic','model_version')
    rows=[dict({k:getattr(r,k) for k in fields},time=r.review_time.isoformat()+'Z' if r.review_time else None)
          for r in query.offset((page-1)*10).limit(10)]
    return _ok(dict(items=rows,total=query.count()))


@admin_bp.put("/password")
def change_password():
    from werkzeug.security import check_password_hash, generate_password_hash
    _, uid = current_identity()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _fail("请输入原密码和新密码")
    old, new = data.get("old"), data.get("new")
    admin = Admin.query.filter_by(id=uid).populate_existing().with_for_update().first()
    if not admin or not isinstance(old, str) or not check_password_hash(admin.password, old):
        return _fail("原密码错误")
    if not isinstance(new, str) or not 1 <= len(new) <= 128 or new == old:
        return _fail("请输入不同的新密码（1–128 位）")
    admin.password = generate_password_hash(new)
    log("修改管理员密码")
    db.session.commit()
    return _ok(msg="密码已修改，请重新登录")


def _pagination():
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    page_size = max(1, min(request.args.get("page_size", 20, type=int) or 20, 100))
    return page, page_size


@admin_bp.get("/users")
def list_users():
    page, page_size = _pagination()
    keyword = (request.args.get("keyword") or "").strip()
    status = request.args.get("status", type=int)
    query = User.query
    if keyword:
        query = query.filter(or_(User.nickname.contains(keyword), User.student_no.contains(keyword)))
    if status in (0, 1):
        query = query.filter(User.status == status)
    total = query.count()
    users = query.order_by(User.create_time.desc(), User.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return _ok({"items": [{
        "id": user.id,
        "student_no": user.student_no,
        "nickname": user.nickname,
        "points": user.points or 0,
        "level": user.level or 1,
        "status": user.status,
        "create_time": format_beijing(user.create_time),
    } for user in users], "total": total, "page": page, "page_size": page_size})


@admin_bp.put("/users/<int:user_id>/status")
def update_user_status(user_id):
    status = (request.get_json() or {}).get("status")
    if status not in (0, 1):
        return _fail("status 只能为 0 或 1")
    user = db.session.get(User, user_id)
    if not user:
        return _fail("用户不存在", 404)
    if user.status != status:
        user.session_version = (user.session_version or 0) + 1
    user.status = status
    log(f"user {user_id} status={status}")
    db.session.commit()
    return _ok({"user_id": user.id, "status": user.status}, "用户状态已更新")


@admin_bp.get("/posts/audit")
def audit_posts():
    page, page_size = _pagination()
    keyword = (request.args.get("keyword") or "").strip()
    status = request.args.get("status", type=int)
    query = Post.query.filter(Post.status.in_((0, 1)))
    if keyword:
        query = query.filter(or_(Post.title.contains(keyword), Post.content.contains(keyword),
                                 Post.id.in_(db.select(Reply.post_id).where(Reply.content.contains(keyword)))))
    if status in (0, 1):
        query = query.filter(Post.status == status)
    total = query.count()
    posts = query.order_by(Post.create_time.desc(), Post.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    user_ids = {post.user_id for post in posts}
    category_ids = {post.category_id for post in posts}
    users = {user.id: user.nickname for user in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}
    categories = {cat.id: display_label(cat.name) for cat in Category.query.filter(Category.id.in_(category_ids)).all()} if category_ids else {}
    attachments = post_media_map([post.id for post in posts])
    reply_counts = dict(db.session.query(Reply.post_id, db.func.count(Reply.id))
                        .filter(Reply.post_id.in_([post.id for post in posts])).group_by(Reply.post_id).all())
    return _ok({"items": [{
        "id": post.id,
        "title": post.title,
        "content": post.content,
        "author": users.get(post.user_id, "未知"),
        "category": categories.get(post.category_id, post.category_label or "未知"),
        "sentiment": post.sentiment_label,
        "emergency": post.emergency,
        "status": post.status,
        "image_count": sum(m["kind"] == "image" for m in attachments.get(post.id, [])),
        "audio_count": sum(m["kind"] == "audio" for m in attachments.get(post.id, [])),
        "reply_count": reply_counts.get(post.id, 0),
        "create_time": format_beijing(post.create_time),
    } for post in posts], "total": total, "page": page, "page_size": page_size})


def _moderated_post_ids():
    return db.select(Post.id).where(Post.status.in_((0, 1)))


@admin_bp.get("/posts/<int:post_id>")
def review_post_detail(post_id):
    """Review a published or hidden post, without changing public visibility."""
    post = db.session.get(Post, post_id)
    if not post or post.status not in (0, 1):
        return _fail("帖子不存在或已删除", 404)
    author = db.session.get(User, post.user_id)
    category = db.session.get(Category, post.category_id)
    return _ok({
        "id": post.id,
        "title": post.title,
        "content": post.content,
        "author": author.nickname if author else "未知",
        "category": display_label(category.name if category else post.category_label),
        "sentiment": post.sentiment_label,
        "emergency": post.emergency,
        "status": post.status,
        "tags": post.tags,
        "create_time": format_beijing(post.create_time),
        "media": media_map(post.id).get(None, []),
    })


@admin_bp.get("/posts/<int:post_id>/media/<media_id>")
def review_post_media(post_id, media_id):
    post = db.session.get(Post, post_id)
    if not post or post.status not in (0, 1):
        return _fail("附件不存在或不可查看", 404)
    media = CommunityMedia.query.filter_by(id=media_id, post_id=post_id).first()
    if not media or media.status != "approved" or not media.payload:
        return _fail("附件不存在或不可查看", 404)
    if media.reply_id is not None:
        reply = db.session.get(Reply, media.reply_id)
        if not reply or reply.post_id != post_id:
            return _fail("附件不存在或不可查看", 404)
    response = send_file(BytesIO(media.payload), mimetype=media.mime, download_name=media.id, max_age=0)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, no-store"
    return response


@admin_bp.get("/posts/<int:post_id>/replies")
def review_post_replies(post_id):
    """Retain parent relationships and hidden comments for moderators only."""
    post = db.session.get(Post, post_id)
    if not post or post.status not in (0, 1):
        return _fail("帖子不存在或已删除", 404)
    replies = Reply.query.filter_by(post_id=post_id).order_by(Reply.create_time.asc(), Reply.id.asc()).all()
    user_ids = {r.user_id for r in replies}
    authors = dict(db.session.query(User.id, User.nickname).filter(User.id.in_(user_ids)).all()) if user_ids else {}
    from ..services.rewards import appearance_for
    appearances = appearance_for(user_ids)
    attachments = media_map(post_id, [r.id for r in replies])
    return _ok({"items": [{
        "reply_id": r.id,
        "parent_id": r.parent_id,
        "author_nickname": authors.get(r.user_id, "未知用户"),
        "appearance": appearances.get(r.user_id, {}),
        "content": r.content,
        "media": attachments.get(r.id, []),
        "hidden": bool(r.hidden),
        "pinned": bool(r.pinned),
        "adopted": bool(r.adopted),
        "like_count": r.like_count or 0,
        "create_time": format_beijing(r.create_time),
    } for r in replies]})


@admin_bp.put("/posts/<int:post_id>/status")
def update_post_status(post_id):
    status = (request.get_json() or {}).get("status")
    if status not in (0, 1):
        return _fail("status 只能为 0 或 1")
    post = db.session.get(Post, post_id, with_for_update=True)
    if not post:
        return _fail("帖子不存在", 404)
    if post.status not in (0, 1):
        return _fail("作者已删除", 409)
    post.status = status
    log(f"post {post_id} status={status}")
    db.session.commit()
    url = current_app.config.get("ML_SEARCH_REINDEX_URL")
    threading.Thread(target=reindex_search_async, args=(url,), daemon=True).start()
    return _ok({"post_id": post.id, "status": post.status}, "帖子状态已更新")


@admin_bp.get("/config/points")
def get_points_config():
    rules = dict(RULES, **{r.action:r.points for r in PointRule.query.all() if r.action in RULES})
    labels = {
        "warm_reply": "温暖回应",
        "post": "发布帖子", "reply": "有效回复", "adopted": "回复被采纳",
        "reply_liked": "回复获赞", "post_replied": "帖子收到回复", "triple_hug": "收到三连关怀",
    }
    return _ok({"rules": [{"action": key, "label": labels[key], "points": value}
                           for key, value in rules.items()], "level_step": LEVEL_STEP,
                "editable": True})


@admin_bp.get("/stats/board")
def stats_board():
    """数据统计看板。"""
    return _ok({
        "users": {"total": User.query.count(), "active": User.query.filter_by(status=1).count(),
                  "disabled": User.query.filter_by(status=0).count()},
        "posts": {"total": Post.query.count(), "active": Post.query.filter_by(status=1).count(),
                  "hidden": Post.query.filter_by(status=0).count()},
        "warnings": {"total": WarningRecord.query.count(),
                     "pending": WarningRecord.query.filter_by(status="pending").count()},
        "reports_pending": Report.query.filter_by(status=0).count(),
        "feedback_pending": Feedback.query.filter_by(status=0).count(),
    })


def log(action):
    db.session.add(AdminLog(admin_id=current_identity()[1], action=action))


@admin_bp.get("/manage/<kind>")
def manage(kind):
    page, size = _pagination()
    keyword = request.args.get("keyword", "").strip()
    state = request.args.get("status", type=int)
    if kind == "reports":
        query = Report.query
        field = Report.reason
        row = lambda r: dict(id=r.id, title=f"{r.target_type} #{r.target_id}",
                             content=r.reason, status=r.status, resolution=r.resolution)
    elif kind == "replies":
        query = Reply.query.filter(Reply.post_id.in_(_moderated_post_ids()))
        if request.args.get("tone") in ("友善", "中性", "攻击"):
            query = query.filter(Reply.result == request.args["tone"])
        field = Reply.content
        row = lambda r: dict(id=r.id, post_id=r.post_id, content=r.content, status=int(not r.hidden),
                             tone=r.result, aggression=r.aggression, sunshine=r.sunshine,
                             create_time=format_beijing(r.create_time))
    elif kind == "categories":
        query = Category.query
        field = Category.name
        row = lambda r: dict(id=r.id, title=display_label(r.name), sort=r.sort, status=r.status)
    elif kind == "logs":
        query = AdminLog.query
        field = AdminLog.action
        row = lambda r: dict(id=r.id, title=f"管理员 #{r.admin_id}", content=r.action,
                             create_time=str(r.created))
    else:
        return _fail("未知列表", 404)
    model = query.column_descriptions[0]["entity"]
    if keyword:
        query = query.filter(field.contains(keyword))
    if state in (0, 1) and model != AdminLog:
        if model == Reply:
            query = query.filter(Reply.hidden.isnot(True) if state else Reply.hidden.is_(True))
        else:
            query = query.filter(model.status == state)
    records = query.order_by(model.id.desc()).offset((page-1)*size).limit(size).all()
    items = [row(r) for r in records]
    if model == Reply and records:
        authors = dict(db.session.query(User.id, User.nickname).filter(User.id.in_({r.user_id for r in records})).all())
        posts = dict(db.session.query(Post.id, Post.title).filter(Post.id.in_({r.post_id for r in records})).all())
        for item, reply in zip(items, records):
            item["author"] = authors.get(reply.user_id, "未知用户")
            item["post_title"] = posts.get(reply.post_id, "原帖不可用")
    if model == Report:
        for target, cls in (("post", Post), ("reply", Reply)):
            ids = {r.target_id for r in records if r.target_type == target}
            available = Post.status.in_((0, 1)) if cls == Post else Reply.post_id.in_(_moderated_post_ids())
            contents = {r.id:r.content for r in cls.query.filter(cls.id.in_(ids), available)}
            for item, report in zip(items, records):
                if report.target_type == target:
                    item["evidence"] = contents.get(report.target_id, "内容已删除")
    return _ok(dict(items=items, total=query.count(), page=page, page_size=size))


@admin_bp.put("/manage/<kind>/<key>")
def change(kind, key):
    data = request.get_json() or {}
    state = data.get("status")
    refresh = False
    if kind == "points":
        value = data.get("points")
        if key not in RULES or type(value) != int or not 0 <= value <= 100:
            return _fail("积分范围为 0–100")
        db.session.merge(PointRule(action=key, points=value))
        log(f"points {key}={value}")
    else:
        if not key.isdecimal() or len(key)>10:
            return _fail("编号无效")
        if kind == "reports":
            report = Report.query.filter_by(id=int(key)).with_for_update().first()
            decision = data.get("decision")
            if not report or report.status:
                return _fail("举报不存在或已处理", 409)
            if decision not in ("dismiss", "hide"):
                return _fail("处理方式无效")
            report.status = 1
            report.resolution = decision
            log(f"report {key} {decision}")
            if decision == "dismiss":
                db.session.commit()
                return _ok()
            kind = {"post":"posts", "reply":"replies"}.get(report.target_type)
            key, state = report.target_id, 0
        cls = {"categories":Category, "posts":Post, "replies":Reply}.get(kind)
        if not cls or type(state) != int or state not in (0,1):
            return _fail("状态无效")
        obj = cls.query.filter_by(id=int(key)).with_for_update().first()
        if not obj or (cls == Post and obj.status not in (0, 1)):
            return _fail("内容已删除", 404)
        if cls == Reply and not db.session.scalar(
            _moderated_post_ids().where(Post.id == obj.post_id).with_for_update()
        ):
            return _fail("内容已删除", 404)
        if cls == Reply:
            from ..services.dynamic_sentiment import update_post_dynamic_sentiment
            obj.hidden = not state
            db.session.flush()
            update_post_dynamic_sentiment(obj.post_id, commit=False)
            from ..services.evolution import snapshot
            snapshot(db.session.get(Post,obj.post_id))
        else:
            if cls == Category:
                order = data.get("sort", obj.sort or 0)
                if type(order) != int or not 0 <= order <= 9999 or (not state and (obj.name=="生活" or obj.is_fallback)):
                    return _fail("请保留兜底板块，排序范围为 0–9999")
                obj.sort = order
                log(f"category {key} sort={order}")
            obj.status = state
            refresh = cls == Post
        log(f"{kind} {key} status={state}")
    db.session.commit()
    if kind == "categories":
        from ..services.community import categories
        categories(True)
    if refresh:
        threading.Thread(target=reindex_search_async,
                         args=(current_app.config.get("ML_SEARCH_REINDEX_URL"),), daemon=True).start()
    return _ok()


@admin_bp.route("/users/<int:uid>/rewards", methods=["GET", "POST"])
def user_rewards(uid):
    import hashlib
    from ..models.incentive import HelpCredit, RewardClaim
    from ..services.point_service import credit_once
    from ..services.rewards import gallery
    user = db.session.get(User, uid)
    if not user:
        return _fail("账号不存在", 404)
    if request.method == "POST":
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return _fail("参数错误")
        points, credits = data.get("points"), data.get("credits")
        token = data.get("token")
        if (type(points) is not int or type(credits) is not int or not -10000 <= points <= 10000
                or not -100 <= credits <= 100 or not points + credits
                or not isinstance(token, str) or not 16 <= len(token) <= 64):
            return _fail("请填写有效的积分和认可修改量（可为负数）")
        key = f"grant:{current_identity()[1]}:{uid}:{token}"
        if db.session.get(RewardClaim, hashlib.sha256(key.encode()).hexdigest()):
            return _fail("该笔奖励已处理，请刷新详情", 409)
        # 先锁定账号再核对余额，避免扣成负数或并发透支。
        user = User.query.filter_by(id=uid).populate_existing().with_for_update().one()
        if points < 0 and (user.points or 0) + points < 0:
            return _fail("扣除后的积分不能小于 0")
        help_before = gallery(user, "help", for_update=True)
        if credits < 0 and help_before["balance"] + credits < 0:
            return _fail("扣除后的可用认可不能小于 0")
        remark = "管理员发放" if points > 0 else "管理员扣除"
        if not credit_once(uid, points, "admin_grant", remark, key):
            return _fail("该笔奖励已处理，请刷新详情", 409)
        if credits > 0:
            for i in range(credits):
                digest = hashlib.sha256(f"{key}:{i}".encode()).hexdigest()
                db.session.add(HelpCredit(pair_key=digest, recipient_id=uid))
        elif credits < 0:
            rows = HelpCredit.query.filter_by(recipient_id=uid).all()
            # 优先扣管理员发放的认可（sha256 摘要键，不含冒号），再扣互助获得的认可。
            rows.sort(key=lambda r: (":" in r.pair_key, r.pair_key))
            for row in rows[:-credits]:
                db.session.delete(row)
        log(f"学生 #{uid} 积分 {points:+d} 互助认可 {credits:+d}")
        db.session.commit()
    help_data = gallery(user, "help")
    return _ok(dict(points=user.points or 0, level=user.level, credits=help_data["balance"],
                    earned=help_data["earned"], titles=[i["name"] for i in help_data["items"] if i["owned"]],
                    posts=Post.query.filter_by(user_id=uid,status=1).count(),
                    replies=Reply.query.join(Post, Reply.post_id==Post.id).filter(
                        Reply.user_id==uid, Post.status==1, Reply.hidden.isnot(True)).count()))


@admin_bp.get("/app-releases")
def list_app_releases():
    from ..models import AppRelease
    from ..services.app_release_service import serialize_release
    rows = AppRelease.query.order_by(AppRelease.version_code.desc()).all()
    latest = next((row for row in rows if row.is_latest), None)
    return _ok({"items": [serialize_release(row, admin=True) for row in rows],
                "latest": serialize_release(latest, admin=True) if latest else None})


@admin_bp.post("/app-releases")
def upload_app_release():
    import os
    import uuid
    from ..models import AppRelease
    from ..services.app_release_service import inspect_apk, release_dir, serialize_release, sha256_file

    file = request.files.get("file")
    if not file or not file.filename:
        return _fail("请选择 APK 文件")
    if not file.filename.lower().endswith(".apk"):
        return _fail("仅支持 .apk 文件")
    raw_code = (request.form.get("versionCode") or "").strip()
    version_name = (request.form.get("versionName") or "").strip()
    notes = (request.form.get("notes") or "").strip()
    force = (request.form.get("force") or "").strip().lower() in ("1", "true", "on", "yes")
    if raw_code and not raw_code.isdecimal():
        return _fail("versionCode 必须为正整数")
    if len(notes) > 2000:
        return _fail("更新说明最多 2000 字")
    if len(version_name) > 32:
        return _fail("versionName 最长 32 字")

    directory = release_dir()
    temp_path = os.path.join(directory, "upload-" + uuid.uuid4().hex + ".apk")
    try:
        file.save(temp_path)
        size = os.path.getsize(temp_path)
        limit = current_app.config.get("MAX_CONTENT_LENGTH") or (32 * 1024 * 1024)
        if size <= 0 or size > limit:
            return _fail("APK 文件为空或超过大小限制")
        try:
            info = inspect_apk(temp_path)
        except ValueError as exc:
            return _fail(str(exc))
        expected_package = current_app.config.get("APP_PACKAGE_NAME", "top.empathia.mobile")
        if info.get("package") and info["package"] != expected_package:
            return _fail("APK 包名必须为 " + expected_package)
        version_code = int(raw_code) if raw_code else None
        if info.get("version_code") is not None:
            if version_code is None:
                version_code = info["version_code"]
            elif version_code != info["version_code"]:
                return _fail("versionCode 与 APK 实际值不一致")
        if info.get("version_name"):
            if not version_name:
                version_name = info["version_name"]
            elif version_name != info["version_name"]:
                return _fail("versionName 与 APK 实际值不一致")
        if version_code is None or version_code <= 0 or not version_name:
            return _fail("无法从 APK 读取版本信息，请确认上传的是有效 APK（服务端需具备 Android build-tools）")
        expected_signer = (current_app.config.get("APP_SIGNER_SHA256") or "").lower()
        if info.get("signer_sha256") and expected_signer and info["signer_sha256"].lower() != expected_signer:
            return _fail("APK 签名证书与当前应用不一致，请使用原签名 keystore 打包")
        max_code = db.session.query(db.func.max(AppRelease.version_code)).filter_by(platform="android").scalar()
        if max_code is not None and version_code <= max_code:
            return _fail(f"该 APK 的 versionCode 为 {version_code}，当前最新已是 {max_code}；请准备 versionCode 更大的新 APK")
        sha = sha256_file(temp_path)
        filename = f"empathia-{version_code}-{sha[:8]}.apk"
        os.replace(temp_path, os.path.join(directory, filename))
        temp_path = None
        AppRelease.query.filter_by(platform="android", is_latest=True).update({"is_latest": False})
        release = AppRelease(platform="android", version_code=version_code, version_name=version_name,
                             filename=filename, sha256=sha, size=size, notes=notes, force=force,
                             is_latest=True, signer_sha256=info.get("signer_sha256"),
                             created_by=current_identity()[1])
        db.session.add(release)
        db.session.flush()
        log(f"app_release {release.id} version={version_name} code={version_code}")
        db.session.commit()
        return _ok(serialize_release(release, admin=True), "版本已发布")
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass


@admin_bp.post("/app-releases/<int:release_id>/activate")
def activate_app_release(release_id):
    import os
    from ..models import AppRelease
    from ..services.app_release_service import release_dir, serialize_release
    release = db.session.get(AppRelease, release_id)
    if not release:
        return _fail("版本不存在", 404)
    if not os.path.isfile(os.path.join(release_dir(), os.path.basename(release.filename))):
        return _fail("安装包文件不存在，无法设为最新版本", 409)
    AppRelease.query.filter_by(platform=release.platform, is_latest=True).update({"is_latest": False})
    release.is_latest = True
    log(f"app_release activate id={release.id} version={release.version_name}")
    db.session.commit()
    return _ok(serialize_release(release, admin=True), "已设为最新版本")

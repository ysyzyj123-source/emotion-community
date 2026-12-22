"""回复路由：回复帖子（回复友善度检测与提示），写入积分。"""
from ..utils.time_util import format_beijing
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required

from .. import db
from ..models import Post, Reply, SentimentResult, User, ReplyReaction
from ..services.mutual_support import REACTIONS
from ..services.evolution import record, similarity, snapshot, EmotionEvent
from ..models.incentive import ReplyLike, Inbox, PointRecord, RewardClaim
import hashlib
from ..services.ml_service import analyze_sentiment, analyze_reply
from ..services.point_service import add_points, reward_text
from ..services.rewards import appearance_for, grant_help
from ..utils.auth_util import current_identity
from ..services.community_media import prepare_media, save_media, media_map, media_summary

reply_bp = Blueprint("reply", __name__)


def _ok(data=None, msg="success", code=0, http=200):
    return jsonify({"code": code, "msg": msg, "data": data}), http


def _fail(msg, code=1, http=400):
    return jsonify({"code": code, "msg": msg}), http


def _claim(key):
    """调用前锁定所属帖子，以帖子为单位串行发奖。"""
    digest = hashlib.sha256(key.encode("utf8")).hexdigest()
    if RewardClaim.query.filter_by(claim_key=digest).with_for_update().first():
        return False
    db.session.add(RewardClaim(claim_key=digest))
    return True


@reply_bp.post("/<int:post_id>")
@jwt_required()
def create_reply(post_id):
    """回复：回复友善度检测（攻击值/阳光值），攻击性内容拦截，有效回复双方获得积分。"""
    role, uid = current_identity()
    if role != "student":
        return _fail("仅学生可回复", http=403)

    post = Post.query.get(post_id)
    if not post or post.status != 1:
        return _fail("帖子不存在或已下架", http=404)

    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("content"), str):
        return _fail("回复内容必须是文本")
    content = data["content"].strip()
    if not content and not data.get('media'):
        return _fail("请填写回复或添加附件")

    # 楼中楼：可指定父回复 parent_id（无上限嵌套）
    parent_id = data.get("parent_id")
    if parent_id is not None and (type(parent_id) is not int or not 0 < parent_id <= 2147483647):
        return _fail("父回复编号无效")
    if parent_id:
        parent = Reply.query.get(parent_id)
        if not parent or parent.hidden or parent.post_id != post_id:
            return _fail("父回复不存在", http=404)
    try:
        media = prepare_media(data.get('media'))
    except ValueError as exc:
        return _fail(str(exc))

    from ..services.review import queue_review
    from ..services.risk_recheck import apply_risk_recheck
    confirmed = False
    context = parent.content if parent_id else post.content
    friend = (analyze_reply(content, context) or {}) if content else {}
    if friend.get("label") == "攻击":
        from itsdangerous import URLSafeTimedSerializer, BadData
        from flask import current_app
        signer = URLSafeTimedSerializer(current_app.config["JWT_SECRET_KEY"], salt="reply-review")
        marker = [uid, post_id, parent_id, hashlib.sha256(
            (content + "\0" + context).encode()).hexdigest()]
        try:
            confirmed = signer.loads(str(data.get("confirmation", "")), max_age=300) == marker
        except BadData:
            confirmed = False
        if not confirmed:
            return jsonify(code=409, confirmation=signer.dumps(marker),
                           msg="这句话可能让对方感到被指责。可以先回应感受，再说出不同意见。"), 409
    pair = similarity(post,content)
    aggression = friend.get("aggression", 0.0)
    sunshine = friend.get("sunshine", 0.0)
    reply_label = friend.get("label", "未评估")
    ai = analyze_sentiment(content) or {}
    ai_valence = max(-1.0, min(1.0, float(ai["valence"]) / 10)) if ai.get("valence") is not None else None
    ai_sentiment = ai.get("sentiment")
    ai_conf = ai.get("sentiment_confidence")
    ai_ver = ai.get("model_version")
    # 保持情感、风险、友善度三种输出独立。
    senti = apply_risk_recheck(content, dict(ai, final_valence=ai_valence))

    # 外部推理结束后才加锁，并重新核实帖子和父评论是否仍然存在。
    post = Post.query.filter_by(id=post_id,status=1).populate_existing().with_for_update().first()
    if not post:
        return _fail("帖子不存在或已下架",http=404)
    if parent_id and not Reply.query.filter_by(id=parent_id,post_id=post_id).filter(Reply.hidden.isnot(True)).with_for_update().first():
        return _fail("原回复已删除",http=404)

    if confirmed and not _claim("tone-confirm:" + data["confirmation"]):
        return _fail("已处理过此条确认，请刷新查看", http=409)
    # 回复友善度结果
    reply = Reply(
        post_id=post_id,
        user_id=uid,
        parent_id=parent_id,
        content=content,
        result=reply_label,
        aggression=aggression,
        sunshine=sunshine,
        ai_sentiment=ai_sentiment,
        ai_valence=ai_valence,
        ai_confidence=ai_conf,
        ai_model_version=ai_ver,
    )
    db.session.add(reply)
    db.session.flush()  # 取 reply.id
    save_media(media, post.id, reply.id)

    # 写情感分析结果
    db.session.add(SentimentResult(
        target_id=reply.id, target_type="reply",
        sentiment=ai_sentiment,
        emergency=senti.get("emergency"),
        score=ai.get("score"),
        valence=ai.get("valence"),
    ))
    queue_review(post_id, content, senti, reply.id)

    recipient = parent.user_id if parent_id else post.user_id
    if recipient != uid:
        db.session.add(Inbox(user_id=recipient, post_id=post_id, kind="reply", reply_id=reply.id,
                             content="有人回复了你的评论" if parent_id else "你的帖子收到新回复"))
    reply_points = author_points = 0
    normalized = reward_text(content)
    if reply_label != "攻击" and recipient != uid and normalized and _claim(f"reply:{post_id}:{uid}:{normalized}"):
        # 以固定顺序锁定涉及的账户，避免互相回复时交叉加锁。
        User.query.filter(User.id.in_([uid,post.user_id])).order_by(User.id).with_for_update().all()
        if post.user_id != uid:
            reply_points = add_points(uid, "reply", f"回复帖子 #{post_id}",
                                      unique_source=normalized, daily_source=str(post.user_id))
            if reply_points and reply_label == "友善" and pair[0] >= 0.5:
                reply_points += add_points(uid, "warm_reply", f"温暖回应 #{post_id}",
                                           unique_source=normalized, daily_source=str(post.user_id))
            author_points = add_points(post.user_id, "post_replied", f"帖子 #{post_id} 收到回复", daily_source=str(uid))
            post_remark = f"发布帖子 #{post_id}"
            if _claim(f"post-engaged:{post_id}") and not PointRecord.query.filter_by(
                user_id=post.user_id, action="post", remark=post_remark
            ).first():
                author_points += add_points(post.user_id, "post", post_remark,
                                            unique_source=reward_text(post.content))

    record(post,content,pair,reply=reply)
    state = snapshot(post)
    if uid == post.user_id and content:
        from ..services.review import review_discussion
        review_discussion(post, state, reply.create_time)
    comment_emo = ai_valence if ai_valence is not None else 0.0
    db.session.commit()

    # 动态社区情感：全量重算该帖 current_valence（讨论氛围，不推断楼主心理变化）
    try:
        from ..services.dynamic_sentiment import update_post_dynamic_sentiment
        dyn = update_post_dynamic_sentiment(post_id)
    except Exception:
        dyn = None

    return _ok({
        "reply_id": reply.id,
        "media_summary": media_summary(media),
        "result": reply.result,
        "reply_points": reply_points,
        "author_points": author_points,
        "comment_emotion": round(comment_emo, 3),
        "post_emotion_value": round(post.emotion_value or 0.0, 3),
        "dynamic_valence": round(dyn.current_valence, 3) if dyn else None,
    }, "回复成功", http=201)


@reply_bp.delete("/<int:reply_id>")
@jwt_required()
def delete_reply(reply_id):
    """删除评论。权限：评论作者本人 / 老师 / 管理员。删除后重算帖子动态情感。"""
    role, uid = current_identity()
    reply = Reply.query.get(reply_id)
    if not reply:
        return _fail("评论不存在", http=404)

    # 权限：作者本人 或 老师/管理员
    if role not in ("teacher", "admin") and (role != "student" or reply.user_id != uid):
        return _fail("无权删除该评论", http=403)

    post_id = reply.post_id
    Post.query.filter_by(id=post_id).with_for_update().first()
    # 按从叶到根的顺序删除，兼容任意深度的嵌套。
    levels = [[reply_id]]
    while True:
        children = [r.id for r in Reply.query.filter(Reply.parent_id.in_(levels[-1])).with_for_update()]
        if not children:
            break
        levels.append(children)
    for ids in reversed(levels):
        EmotionEvent.query.filter(EmotionEvent.reply_id.in_(ids)).delete(synchronize_session=False)
        ReplyLike.query.filter(ReplyLike.reply_id.in_(ids)).delete(synchronize_session=False)
        ReplyReaction.query.filter(ReplyReaction.reply_id.in_(ids)).delete(synchronize_session=False)
        SentimentResult.query.filter(SentimentResult.target_type=="reply",
                                     SentimentResult.target_id.in_(ids)).delete(synchronize_session=False)
        Reply.query.filter(Reply.id.in_(ids)).delete(synchronize_session=False)
    snapshot(db.session.get(Post,post_id))
    db.session.commit()

    # 重算帖子动态情感（删除评论后 current_valence 变化）
    dyn = None
    try:
        from ..services.dynamic_sentiment import update_post_dynamic_sentiment
        dyn = update_post_dynamic_sentiment(post_id)
    except Exception:
        pass

    return _ok({
        "reply_id": reply_id,
        "post_id": post_id,
        "dynamic_valence": round(dyn.current_valence, 3) if dyn else None,
    }, "删除成功")


@reply_bp.get("/post/<int:post_id>")
@jwt_required()
def list_replies(post_id):
    """某个帖子的回复列表（两级：主楼 + 主楼下平铺回复，不再无限嵌套）。"""
    role, uid = current_identity()
    post = db.session.get(Post, post_id)
    if not post or post.status != 1:
        return _fail("帖子不存在或已下架", http=404)
    replies = Reply.query.filter_by(post_id=post_id).filter(Reply.hidden.isnot(True)).order_by(Reply.adopted.desc(),Reply.create_time.asc()).all()
    liked = {r.reply_id for r in ReplyLike.query.join(Reply, Reply.id==ReplyLike.reply_id)
             .filter(ReplyLike.user_id==uid,ReplyLike.active.is_(True),Reply.post_id==post_id)} if role=="student" else set()
    is_owner = role == "student" and post.user_id == uid
    can_adopt = is_owner and not Reply.query.filter_by(post_id=post_id,adopted=True).first()
    from ..services.community import author_names
    authors = author_names(r.user_id for r in replies)

    appearances = appearance_for(authors)
    attachments = media_map(post_id, [r.id for r in replies])
    reactions = {}
    mine = {}
    for row in ReplyReaction.query.filter(ReplyReaction.reply_id.in_([r.id for r in replies])):
        counts = reactions.setdefault(row.reply_id, {})
        counts[row.kind] = counts.get(row.kind, 0) + 1
        if role == 'student' and row.user_id == uid:
            mine.setdefault(row.reply_id, []).append(row.kind)

    relevance = {event.reply_id: event.features.get("relevance", 0)
                 for event in EmotionEvent.query.filter_by(post_id=post_id, kind="reply")}
    def _item(r, reply_to=None):
        return {
            "reply_id": r.id,
            "content": r.content,
            "media": attachments.get(r.id, []),
            "result": r.result if role in ("teacher", "admin") or (role == "student" and uid == r.user_id)
                      else ("友善" if r.result == "友善" else None),
            "warm_relevant": r.result == "友善" and (relevance.get(r.id) or 0) >= 0.5,
            "adopted": r.adopted,
            "pinned": bool(r.pinned),
            "appearance": appearances.get(r.user_id, {}),
            "can_pin": is_owner,
            "like_count": r.like_count,
            "author_nickname": authors.get(r.user_id, "匿名"),
            "reply_to_nickname": reply_to,
            "liked": r.id in liked,
            "reactions": reactions.get(r.id, {}),
            "my_reactions": mine.get(r.id, []),
            "can_adopt": can_adopt and r.user_id != uid,
            "is_mine": role=="student" and r.user_id == uid,  # 当前登录用户是否这条回复的作者（仅本人可见[我]）
            "create_time": format_beijing(r.create_time),
            "parent_id": r.parent_id,
            "children": [],
        }

    reply_obj = {r.id: r for r in replies}

    roots_by_id = {}
    def top_ancestor(reply_id):
        path = []
        cur = reply_id
        while cur not in roots_by_id:
            path.append(cur)
            parent = reply_obj[cur].parent_id
            if parent not in reply_obj or parent in path:
                break
            cur = parent
        root = roots_by_id.get(cur,cur)
        for item in path:
            roots_by_id[item] = root
        return root

    node_map = {}
    for r in replies:
        parent = reply_obj.get(r.parent_id) if r.parent_id else None
        reply_to = authors.get(parent.user_id,"匿名") if parent else None
        node_map[r.id] = _item(r, reply_to)

    roots = []
    for r in replies:
        node = node_map[r.id]
        if r.parent_id and r.parent_id in node_map:
            top_id = top_ancestor(r.id)
            # 挂到最顶层祖先的 children（平铺），不递归
            node_map[top_id]["children"].append(node)
        else:
            roots.append(node)
    for root in roots:
        root["children"].sort(key=lambda item: not item["pinned"])
    roots.sort(key=lambda item: not (item["pinned"] or any(child["pinned"] for child in item["children"])))
    assessed = [r for r in replies if r.content and r.result in ("中性", "友善", "攻击")]
    return _ok({"items": roots, "atmosphere": {
        "assessed": len(assessed), "friendly": sum(r.result == "友善" for r in assessed)
    }})


@reply_bp.route('/<int:reply_id>/reaction/<kind>', methods=['PUT', 'DELETE'])
@jwt_required()
def reaction(reply_id, kind):
    role, uid = current_identity()
    if role != 'student':
        return _fail('仅学生可操作', http=403)
    if kind not in REACTIONS or (request.method == 'PUT' and kind != 'warm'):
        return _fail('反馈类型无效')
    pid = db.session.query(Reply.post_id).filter_by(id=reply_id).scalar()
    post = Post.query.filter_by(id=pid, status=1).with_for_update().first()
    reply = Reply.query.filter_by(id=reply_id).filter(Reply.hidden.isnot(True)).with_for_update().first()
    if not post or not reply:
        return _fail('回复不可用', http=404)
    if reply.user_id == uid:
        return _fail('不能给自己的回复反馈', http=403)
    row = db.session.get(ReplyReaction, (uid, reply_id, kind), with_for_update=True)
    if request.method == 'PUT' and not row:
        db.session.add(ReplyReaction(user_id=uid, reply_id=reply_id, kind=kind))
    if request.method == 'DELETE' and row:
        db.session.delete(row)
    if (request.method == "PUT") != bool(row):
        snapshot(post)
    db.session.commit()
    return _ok()


@reply_bp.route("/<int:reply_id>/pin", methods=["PUT", "DELETE"])
@jwt_required()
def pin_reply(reply_id):
    role, uid = current_identity()
    if role != "student":
        return _fail("只有楼主可以置顶评论", http=403)
    post_id = db.session.query(Reply.post_id).filter_by(id=reply_id).scalar()
    post = Post.query.filter_by(id=post_id, status=1).with_for_update().first()
    if not post:
        return _fail("帖子或评论不存在", http=404)
    if post.user_id != uid:
        return _fail("只有楼主可以置顶评论", http=403)
    reply = Reply.query.filter_by(id=reply_id, post_id=post_id).filter(
        Reply.hidden.isnot(True)
    ).with_for_update().first()
    if not reply:
        return _fail("评论不存在", http=404)

    pinned = request.method == "PUT"
    if pinned:
        Reply.query.filter_by(post_id=post_id, pinned=True).filter(Reply.id != reply_id).update(
            {Reply.pinned: False}, synchronize_session=False
        )
    reply.pinned = pinned
    db.session.commit()
    return _ok({"pinned": pinned})


@reply_bp.route("/<int:reply_id>/like", methods=["PUT","DELETE"])
@reply_bp.put("/<int:reply_id>/adopt")
@jwt_required()
def interact(reply_id):
    role, uid = current_identity()
    if role != "student":
        return _fail("仅学生可操作", http=403)
    pid = db.session.query(Reply.post_id).filter_by(id=reply_id).scalar()
    post = Post.query.filter_by(id=pid, status=1).with_for_update().first()
    reply = Reply.query.filter_by(id=reply_id).filter(Reply.hidden.isnot(True)).with_for_update().first()
    if not post or not reply:
        return _fail("帖子或回复不可用", http=404)
    if uid == reply.user_id:
        return _fail("不能给自己的回复点赞或采纳", http=403)
    award = None
    if request.path.endswith("/adopt"):
        if uid != post.user_id:
            return _fail("只有楼主可以采纳", http=403)
        if not reply.adopted:
            if Reply.query.filter_by(post_id=pid,adopted=True).with_for_update().first():
                return _fail("已采纳其他回复", http=409)
            reply.adopted = True
            if _claim(f"adopted:{pid}"):
                if grant_help(uid, reply.user_id):
                    award = ("adopted", "楼主标记你的回复为有帮助")
                else:
                    db.session.add(Inbox(user_id=reply.user_id, post_id=pid, kind="reply", reply_id=reply.id, content="楼主标记你的回复为有帮助"))
            else:
                db.session.add(Inbox(user_id=reply.user_id,post_id=pid,kind="reply",reply_id=reply.id,content="楼主采纳了你的回复"))
    else:
        like = ReplyLike.query.filter_by(user_id=uid,reply_id=reply_id).with_for_update().first()
        active = request.method == "PUT"
        if active != bool(like and like.active):
            if like is None:
                like = ReplyLike(user_id=uid,reply_id=reply_id)
                db.session.add(like)
                award = ("reply_liked","你的回复获得了赞")
            like.active = active
            reply.like_count = max(0,(reply.like_count or 0)+(1 if active else -1))
    if award:
        points = add_points(reply.user_id, award[0], f"{award[1]} · 帖子 #{pid}",
                            daily_source=str(uid))
        message = award[1]
        if award[0] == "adopted":
            message += "，互助认可 +1"
        if points:
            message += f"，积分 +{points}"
        db.session.add(Inbox(user_id=reply.user_id, post_id=pid, kind="reply", reply_id=reply.id, content=message))
    snapshot(post)
    db.session.commit()
    return _ok({"like_count":reply.like_count, "adopted":bool(reply.adopted)})

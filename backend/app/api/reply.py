"""回复路由：回复帖子（回复友善度检测，攻击性内容拦截），写入积分。"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required

from .. import db
from ..models import Post, Reply, SentimentResult
from ..services.ml_service import analyze_sentiment, analyze_reply
from ..services.point_service import add_points
from ..utils.auth_util import current_identity

reply_bp = Blueprint("reply", __name__)


def _ok(data=None, msg="success", code=0, http=200):
    return jsonify({"code": code, "msg": msg, "data": data}), http


def _fail(msg, code=1, http=400):
    return jsonify({"code": code, "msg": msg}), http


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

    data = request.get_json() or {}
    content = (data.get("content") or "").strip()
    if not content:
        return _fail("回复内容不能为空")

    # 楼中楼：可指定父回复 parent_id（无上限嵌套）
    parent_id = data.get("parent_id")
    if parent_id:
        parent = Reply.query.get(parent_id)
        if not parent or parent.post_id != post_id:
            return _fail("父回复不存在", http=404)

    # 回复友善度检测：调回复模型(5053)算攻击值/阳光值，仅记录不拦截
    friend = analyze_reply(content)
    if friend:
        aggression = friend.get("aggression", 0.0)
        sunshine = friend.get("sunshine", 0.0)
        reply_label = friend.get("label")
        senti = {}
    else:
        # 降级：用发帖情感模型判断（只记录，不拦截）
        senti = analyze_sentiment(content) or {}
        aggression = senti.get("score", 0.0)
        sunshine = senti.get("valence", 0.0)
        reply_label = senti.get("sentiment")

    # 评论 AI 情感（调 5051 发帖情感模型，取 valence/sentiment/confidence，用于动态社区情感）
    ai_valence = None
    ai_sentiment = None
    ai_conf = None
    ai_ver = None
    try:
        ai = analyze_sentiment(content) or {}
        if ai.get("valence") is not None:
            ai_valence = max(-1.0, min(1.0, float(ai["valence"]) / 10.0))  # 归一化 -1~+1
        ai_sentiment = ai.get("sentiment")
        ai_conf = ai.get("sentiment_confidence")
        ai_ver = ai.get("model_version")
    except Exception:
        pass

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

    # 写情感分析结果
    db.session.add(SentimentResult(
        target_id=reply.id, target_type="reply",
        sentiment=reply_label,
        emergency=senti.get("emergency"),
        score=aggression,
        valence=sunshine,
    ))

    # 积分：回复者 +2；帖子楼主被回复 +3（自己回复自己不重复加）
    reply_points = add_points(uid, "reply", f"回复帖子 #{post_id}")
    author_points = 0
    if post.user_id != uid:
        author_points = add_points(post.user_id, "post_replied", f"帖子 #{post_id} 收到回复")

    # 帖子整体情感值随评论加减：评论情感值 = 阳光值 - 攻击值 (映射到 -1~+1)
    comment_emo = max(-1.0, min(1.0, sunshine - aggression))
    post.emotion_value = max(-10.0, min(10.0, (post.emotion_value or 0.0) + comment_emo))

    db.session.commit()

    # 动态社区情感：全量重算该帖 current_valence（初始0.7 + 评论加权0.3）
    try:
        from ..services.dynamic_sentiment import update_post_dynamic_sentiment
        dyn = update_post_dynamic_sentiment(post_id)
    except Exception:
        dyn = None

    return _ok({
        "reply_id": reply.id,
        "result": reply.result,
        "reply_points": reply_points,
        "author_points": author_points,
        "comment_emotion": round(comment_emo, 3),
        "post_emotion_value": round(post.emotion_value, 3),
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
    if reply.user_id != uid and role not in ("teacher", "admin"):
        return _fail("无权删除该评论", http=403)

    post_id = reply.post_id
    # 删除该评论的子回复（楼中楼子评论一并删除）
    Reply.query.filter_by(parent_id=reply_id).delete()
    # 删除情感分析结果
    SentimentResult.query.filter_by(target_id=reply_id, target_type="reply").delete()
    db.session.delete(reply)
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
    replies = Reply.query.filter_by(post_id=post_id).order_by(Reply.create_time.asc()).all()
    from ..models.user import User

    def _item(r, reply_to=None):
        author = User.query.get(r.user_id)
        return {
            "reply_id": r.id,
            "content": r.content,
            "result": r.result,
            "adopted": r.adopted,
            "like_count": r.like_count,
            "author_nickname": author.nickname if author else "匿名",
            "reply_to_nickname": reply_to,
            "is_mine": (r.user_id == uid),  # 当前登录用户是否这条回复的作者（仅本人可见[我]）
            "user_id": r.user_id,
            "create_time": r.create_time.strftime("%Y-%m-%d %H:%M") if r.create_time else None,
            "parent_id": r.parent_id,
            "children": [],
        }

    reply_obj = {r.id: r for r in replies}

    # 找每条回复的最顶层祖先 id（沿 parent 链向上）
    def top_ancestor(reply_id):
        seen = set()
        cur = reply_obj.get(reply_id)
        while cur and cur.parent_id and cur.parent_id in reply_obj and cur.parent_id not in seen:
            seen.add(cur.parent_id)
            cur = reply_obj.get(cur.parent_id)
        return cur.id if cur else reply_id

    # 构建 id -> node；子回复的 reply_to = 其父回复的作者昵称
    def nickname_of(uid):
        u = User.query.get(uid)
        return u.nickname if u else "匿名"

    node_map = {}
    for r in replies:
        parent = reply_obj.get(r.parent_id) if r.parent_id else None
        reply_to = nickname_of(parent.user_id) if parent else None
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
    return _ok({"items": roots})

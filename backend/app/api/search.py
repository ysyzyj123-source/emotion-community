"""Hybrid 搜索路由：GET /api/search/posts?q=...&page=1&page_size=20

转发到独立 Search Service(5054)，返回：
  { query, total, items: [{post_id,title,category,score,bm25_score,semantic_score,snippet,created_at,comment_count}] }
"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from ..models import Post
from sqlalchemy import or_
from ..services.ml_service import search_posts as ml_search

search_bp = Blueprint("search", __name__)


@search_bp.get("/posts")
@jwt_required()
def search_posts_route():
    q = (request.args.get("q") or "").strip()
    if not q:
        return jsonify({"code": 1, "msg": "请输入搜索关键词"}), 400
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    page_size = max(1, min(request.args.get("page_size", 20, type=int) or 20, 50))

    if len(q) > 100:
        return jsonify({"code": 1, "msg": "关键词最长 100 字"}), 400
    category = request.args.get("category_id", type=int)
    base = Post.query.filter(Post.status == 1)
    from ..services.community import support_filter, support
    mode_filter = request.args.get("support") or ("legacy_waiting" if request.args.get("waiting") == "1" else None)
    base = support_filter(base, mode_filter)
    if category:
        base = base.filter(Post.category_id == category)
    # 一次取完整候选，再按当前数据库状态过滤并分页，避免旧索引显示已下架内容。
    hits, _ = ml_search(q, page=1, page_size=100, top_k=100)
    ids = list(dict.fromkeys(h["post_id"] for h in hits if isinstance(h, dict) and h.get("post_id")))
    found = {p.id:p for p in base.filter(Post.id.in_(ids)).all()} if ids else {}
    mode = "semantic" if found else "keyword"
    offset = (page-1)*page_size
    if found:
        ranked = [found[i] for i in ids if i in found]
        total = len(ranked)
        posts = ranked[offset:offset+page_size]
    else:
        query = base.filter(or_(*(col.contains(q, autoescape=True) for col in (Post.title,Post.content,Post.tags))))
        total = query.count()
        posts = query.order_by(Post.create_time.desc(),Post.id.desc()).offset(offset).limit(page_size).all()
    counts = support(posts)
    metadata = {h["post_id"]:h for h in hits if isinstance(h,dict) and h.get("post_id") in found}
    items = [dict({k:metadata.get(p.id,{}).get(k) for k in ("score","bm25_score","semantic_score","freshness")},
                  post_id=p.id,title=p.title,content=p.content[:120],snippet=p.content[:120], seeking_support=p.seeking_support,
                  **counts.get(p.id,dict(responses=0,supporters=0)),
                  comment_count=counts.get(p.id,{}).get("responses",0),
                  category=p.category_label,created_at=p.create_time.isoformat() if p.create_time else None,
                  category_id=p.category_id, sentiment=p.sentiment_label,emergency=p.emergency,
                  tags=p.tags,emotion_value=round(p.emotion_value or 0.,2),
                  create_time=p.create_time.strftime("%Y-%m-%d %H:%M") if p.create_time else None)
             for p in posts]
    return jsonify({"code": 0, "msg": "ok", "data": {
        "query": q, "mode": mode, "pages": (total+page_size-1)//page_size,
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items,
    }})

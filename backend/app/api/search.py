"""Hybrid 搜索路由：GET /api/search/posts?q=...&page=1&page_size=20

转发到独立 Search Service(5054)，返回：
  { query, total, items: [{post_id,title,category,score,bm25_score,semantic_score,snippet,created_at,comment_count}] }
"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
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

    items, total = ml_search(q, page=page, page_size=page_size,
                             top_k=min(max(page * page_size, 20), 100))
    return jsonify({"code": 0, "msg": "ok", "data": {
        "query": q,
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items,
    }})

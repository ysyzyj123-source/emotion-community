# -*- coding: utf-8 -*-
"""Hybrid Search Service（5054）：BM25 + text2vec + FAISS。

接口：
  POST /search           body {"q": "...", "top_k": 20}  → hybrid 结果
  POST /search/bm25      body {"q": "..."}                → 仅 BM25（论文对比）
  POST /search/vector    body {"q": "..."}                → 仅向量（论文对比）
  POST /index/reindex                                       → 全量重建索引
  GET  /health                                              → 健康检查
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(__file__))
from flask import Flask, request, jsonify
from search_engine import SearchEngine

app = Flask(__name__)
engine = SearchEngine()

_EMG = ["正常", "关注", "紧急"]


def _ok(data=None, msg="ok"):
    return jsonify({"code": 0, "msg": msg, "data": data})


@app.get("/health")
def health():
    n = len(engine.docs) if engine.docs else 0
    return _ok({"status": "up", "indexed_posts": n, "version": "hybrid_search_v1"})


@app.post("/search")
def search():
    body = request.get_json() or {}
    q = (body.get("q") or "").strip()
    top_k = int(body.get("top_k") or 20)
    if not q:
        return jsonify({"code": 1, "msg": "query empty"}), 400
    items = engine.search(q, top_k=top_k)
    return _ok({"query": q, "total": len(items), "items": items})


@app.post("/search/bm25")
def search_bm25():
    q = (request.get_json() or {}).get("q", "").strip()
    if not q:
        return jsonify({"code": 1, "msg": "query empty"}), 400
    return _ok({"query": q, "items": engine.search_bm25_only(q)})


@app.post("/search/vector")
def search_vector():
    q = (request.get_json() or {}).get("q", "").strip()
    if not q:
        return jsonify({"code": 1, "msg": "query empty"}), 400
    return _ok({"query": q, "items": engine.search_vector_only(q)})


@app.post("/index/reindex")
def reindex():
    try:
        engine.build_index()
        return _ok({"indexed": len(engine.docs)})
    except Exception as ex:
        return jsonify({"code": 1, "msg": f"reindex failed: {ex}"}), 500


if __name__ == "__main__":
    print("[Search] loading index ...")
    try:
        engine.load_index()
    except Exception:
        print("[Search] index missing, building ...")
        engine.build_index()
    print(f"[Search] hybrid_search_v1 ready on 5054 ({len(engine.docs)} posts)")
    app.run(host="0.0.0.0", port=5054, debug=False, use_reloader=False)

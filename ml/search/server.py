# -*- coding: utf-8 -*-
"""Hybrid Search Service（5054）：BM25 + text2vec + FAISS。

接口：
  POST /search           body {"q": "...", "top_k": 20}  → hybrid 结果
  POST /search/bm25      body {"q": "..."}                → 仅 BM25（论文对比）
  POST /search/vector    body {"q": "..."}                → 仅向量（论文对比）
  POST /index/reindex                                       → 全量重建索引
  GET  /health                                              → 健康检查
"""
import os, sys, threading, time
sys.path.insert(0, os.path.dirname(__file__))
from flask import Flask, request, jsonify
from search_engine import SearchEngine

app = Flask(__name__)
engine = SearchEngine()
MODEL_VERSION = "search_campus_frozen" if os.getenv("EMPATHIA_CAMPUS_RELEASE") else "hybrid_search_v1"
_reindex_lock = threading.Lock()
_reindex_requested = False
_reindex_running = False
_reindex_error = None


def _ok(data=None, msg="ok"):
    return jsonify({"code": 0, "msg": msg, "data": data})


@app.get("/health")
def health():
    n = len(engine.docs) if engine.docs else 0
    with _reindex_lock:
        state = "rebuilding" if _reindex_running else "idle"
        error = _reindex_error
    return _ok({"status": "up", "indexed_posts": n, "version": MODEL_VERSION,
                "reindex_state": state, "last_reindex_error": error})


@app.post("/search/pair")
def pair():
    data = request.get_json(silent=True)
    texts = data.get("texts") if isinstance(data, dict) else None
    if not isinstance(texts,list) or len(texts)!=2 or not all(
            isinstance(t,str) and 0<len(t)<=512 for t in texts):
        return jsonify({"code":1,"msg":"invalid pair"}),400
    left, right = engine._encode(texts)
    return _ok({"similarity":float(left @ right)})


@app.post("/search")
def search():
    body = request.get_json() or {}
    q = (body.get("q") or "").strip()
    try:
        top_k = max(1, min(int(body.get("top_k") or 20), 100))
    except (TypeError, ValueError):
        return jsonify({"code": 1, "msg": "top_k invalid"}), 400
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
    global _reindex_requested, _reindex_running
    with _reindex_lock:
        _reindex_requested = True
        if _reindex_running:
            return _ok({"accepted": True, "state": "coalesced"}, "reindex queued"), 202
        _reindex_running = True
    threading.Thread(target=_reindex_worker, daemon=True).start()
    return _ok({"accepted": True, "state": "scheduled"}, "reindex scheduled"), 202


def _reindex_worker():
    """串行重建；构建期间到达的多个请求合并为下一轮，避免并发写索引。"""
    global _reindex_requested, _reindex_running, _reindex_error
    while True:
        time.sleep(0.25)  # 合并短时间内连续发布产生的刷新请求
        with _reindex_lock:
            if not _reindex_requested:
                _reindex_running = False
                return
            _reindex_requested = False
        try:
            engine.build_index()
            with _reindex_lock:
                _reindex_error = None
        except Exception as ex:
            app.logger.exception("Search index rebuild failed")
            with _reindex_lock:
                _reindex_error = str(ex)[:300]


if __name__ == "__main__":
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from model_metrics import register_metrics
    register_metrics(app, lambda: "hybrid_search_v1")
    print("[Search] loading index ...")
    try:
        engine.load_index()
    except Exception:
        print("[Search] index missing, building ...")
        engine.build_index()
    print(f"[Search] hybrid_search_v1 ready on 5054 ({len(engine.docs)} posts)")
    app.run(host=os.getenv("ML_SERVICE_HOST", "127.0.0.1"), port=5054,
            debug=False, use_reloader=False)

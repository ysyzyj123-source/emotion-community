# -*- coding: utf-8 -*-
"""Hybrid Search v1 引擎：BM25 + text2vec 语义 + FAISS 向量检索。

流程：
  用户 query
    ├─ jieba 分词 → BM25 关键词召回 Top50
    └─ text2vec encode → FAISS 语义召回 Top50
        ↓
    union candidates
        ↓
    归一化融合：final = 0.55*semantic + 0.35*bm25 + 0.10*freshness
        ↓
    TopK 排序返回

数据：
  MySQL post 表（title/content/category_label/create_time）+ reply count 作为 comment_count
  向量：text2vec-base-chinese 768d（normalize_embeddings=True，FAISS 用内积=余弦）
  索引保存到 ml/data/search/
"""
import os
import json
import time
import numpy as np
import jieba
import pymysql

INDEX_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "data", "search"))
MODEL_NAME = "shibing624/text2vec-base-chinese"

# ===== 融合权重 =====
W_SEMANTIC = 0.55
W_BM25 = 0.35
W_FRESH = 0.10

BM25_TOP_K = 50
VECTOR_TOP_K = 50
FINAL_TOP_K = 20

MYSQL = dict(
    host=os.getenv("MYSQL_HOST", "127.0.0.1"),
    port=int(os.getenv("MYSQL_PORT", "3306")),
    user=os.getenv("MYSQL_USER", "root"),
    password=os.getenv("MYSQL_PASSWORD", "root"),
    database=os.getenv("MYSQL_DB", "emotion_community"),
    charset="utf8mb4",
)


def _connect():
    return pymysql.connect(**MYSQL)


class SearchEngine:
    def __init__(self):
        self.model = None
        self.docs = []          # list[dict] post 元数据（有序，index 对应）
        self.bm25 = None
        self.bm25_corpus = None  # list[list[str]] 已分词文档
        self.index = None        # faiss index
        self.embeddings = None   # np.ndarray [N,768]

    # ---------- 模型加载 ----------
    def _load_model(self):
        if self.model is None:
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(MODEL_NAME)
        return self.model

    def _encode(self, texts):
        m = self._load_model()
        return m.encode(texts, normalize_embeddings=True)

    # ---------- 数据 ----------
    def load_posts_from_db(self):
        """从 MySQL 读取全部在架帖子。"""
        conn = _connect()
        cur = conn.cursor(pymysql.cursors.DictCursor)
        sql = """
            SELECT p.id, p.title, p.content, p.category_label, p.create_time,
                   (SELECT COUNT(*) FROM reply r WHERE r.post_id = p.id) AS comment_count
            FROM post p
            WHERE p.status = 1
            ORDER BY p.id
        """
        cur.execute(sql)
        rows = cur.fetchall()
        cur.close(); conn.close()
        docs = []
        for r in rows:
            docs.append({
                "post_id": r["id"],
                "title": r["title"] or "",
                "content": r["content"] or "",
                "category": r["category_label"] or "生活",
                "created_at": r["create_time"].strftime("%Y-%m-%d %H:%M:%S") if r["create_time"] else None,
                "created_ts": r["create_time"].timestamp() if r["create_time"] else time.time(),
                "comment_count": r["comment_count"] or 0,
            })
        return docs

    @staticmethod
    def _tokenize(text):
        return [w for w in jieba.lcut(text.lower()) if w.strip()]

    # ---------- 索引构建/保存/加载 ----------
    def _build(self, docs, save=True):
        """对给定帖子列表构建内存索引（encode + BM25 + FAISS）。"""
        from rank_bm25 import BM25Okapi
        import faiss
        texts = [d["title"] + " " + d["content"] for d in docs]
        print(f"[Search] 帖子数 {len(docs)}，开始 encode ...")
        if texts:
            embs = np.asarray(self._encode(texts), dtype="float32")
            corpus = [self._tokenize(t) for t in texts]
            bm25 = BM25Okapi(corpus)
            dim = embs.shape[1]
        else:
            dim = int(self._load_model().get_sentence_embedding_dimension())
            embs = np.empty((0, dim), dtype="float32")
            corpus = []
            bm25 = None
        index = faiss.IndexFlatIP(dim)
        if len(embs):
            index.add(embs)

        self.docs, self.bm25_corpus, self.bm25, self.index, self.embeddings = docs, corpus, bm25, index, embs
        if save:
            self.save_index()
        print(f"[Search] 索引构建完成：{len(docs)} 帖，dim={dim}")

    def build_from_docs(self, docs):
        """从外部帖子列表建内存索引（用于独立验收，不写磁盘索引）。docs 需含
        post_id/title/content/category/created_ts/comment_count 等字段。"""
        self._build(docs, save=False)

    def build_index(self):
        """全量构建索引（从 MySQL 读帖子 → encode → BM25 + FAISS），并落盘。"""
        self._build(self.load_posts_from_db(), save=True)

    def save_index(self):
        import faiss
        os.makedirs(INDEX_DIR, exist_ok=True)
        # faiss C++ 文件 IO 无法写中文路径，改用序列化 bytes + Python open
        with open(os.path.join(INDEX_DIR, "faiss.index"), "wb") as f:
            f.write(faiss.serialize_index(self.index))
        np.save(os.path.join(INDEX_DIR, "embeddings.npy"), self.embeddings)
        # meta 只存展示字段，不存全文以减小体积；搜索文本由 title+content 重算
        meta = [{"post_id": d["post_id"], "title": d["title"], "content": d["content"],
                 "category": d["category"], "created_at": d["created_at"],
                 "created_ts": d["created_ts"], "comment_count": d["comment_count"]} for d in self.docs]
        with open(os.path.join(INDEX_DIR, "meta.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False)
        with open(os.path.join(INDEX_DIR, "bm25_corpus.json"), "w", encoding="utf-8") as f:
            json.dump(self.bm25_corpus, f, ensure_ascii=False)

    def load_index(self):
        import faiss
        from rank_bm25 import BM25Okapi
        with open(os.path.join(INDEX_DIR, "meta.json"), "r", encoding="utf-8") as f:
            self.docs = json.load(f)
        with open(os.path.join(INDEX_DIR, "bm25_corpus.json"), "r", encoding="utf-8") as f:
            self.bm25_corpus = json.load(f)
        self.embeddings = np.load(os.path.join(INDEX_DIR, "embeddings.npy"))
        with open(os.path.join(INDEX_DIR, "faiss.index"), "rb") as f:
            self.index = faiss.deserialize_index(np.frombuffer(f.read(), dtype=np.uint8))
        self.bm25 = BM25Okapi(self.bm25_corpus) if self.bm25_corpus else None
        print(f"[Search] 加载索引：{len(self.docs)} 帖")

    # ---------- 搜索 ----------
    def search(self, query, top_k=FINAL_TOP_K):
        if not query or self.index is None or not self.docs:
            return []
        import faiss
        # 语义召回
        qv = self._encode([query]).astype("float32")
        sem_scores, sem_idx = self.index.search(qv, min(VECTOR_TOP_K, len(self.docs)))
        sem_hits = {int(idx): float(score) for idx, score in zip(sem_idx[0], sem_scores[0]) if idx >= 0}

        # BM25 召回
        q_tokens = self._tokenize(query)
        bm25_scores = self.bm25.get_scores(q_tokens)
        top_bm25 = np.argsort(bm25_scores)[::-1][:BM25_TOP_K]
        bm25_hits = {int(i): float(bm25_scores[i]) for i in top_bm25 if bm25_scores[i] > 0}

        # union
        candidates = set(sem_hits.keys()) | set(bm25_hits.keys())
        if not candidates:
            return []

        # 归一化：semantic 用原始 cosine（normalize 后内积，clamp [0,1]），
        # 不用 min-max——min-max 会把 union 内相对最高的不相关噪声放大到 1.0
        # bm25 用候选内 min-max（BM25 分数无界，需相对归一）
        bm25_vals = [bm25_hits.get(i, 0.0) for i in candidates]
        bm25_min, bm25_max = min(bm25_vals), max(bm25_vals)

        def _norm(v, lo, hi):
            if hi <= lo:
                return 1.0 if hi > 0 else 0.0
            return (v - lo) / (hi - lo)

        results = []
        for i in candidates:
            d = self.docs[i]
            sem_norm = max(0.0, sem_hits.get(i, 0.0))  # 原始 cosine ∈ [0,1]
            bm25_norm = _norm(bm25_hits.get(i, 0.0), bm25_min, bm25_max)
            age_days = max(0.0, (time.time() - d["created_ts"]) / 86400.0)
            fresh = 1.0 / (1.0 + age_days * 0.1)
            final = W_SEMANTIC * sem_norm + W_BM25 * bm25_norm + W_FRESH * fresh
            results.append({
                "post_id": d["post_id"],
                "title": d["title"],
                "category": d["category"],
                "content": d["content"],
                "snippet": self._make_snippet(d["title"] + " " + d["content"], query),
                "created_at": d["created_at"],
                "comment_count": d["comment_count"],
                "semantic_score": round(sem_norm, 4),
                "bm25_score": round(bm25_norm, 4),
                "freshness": round(fresh, 4),
                "score": round(final, 4),
            })
        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]

    @staticmethod
    def _make_snippet(text, query, width=60):
        """截取包含查询词的片段作为摘要；无命中则取开头。"""
        text = text.strip()
        if not query:
            return text[:width]
        # 在标题优先；否则内容中找 query 首次出现位置
        idx = text.find(query)
        if idx < 0:
            # 找 query 第一个词
            for w in [w for w in jieba.lcut(query) if len(w) >= 2]:
                j = text.find(w)
                if j >= 0:
                    idx = j
                    break
        if idx < 0:
            return text[:width]
        start = max(0, idx - 10)
        return ("..." if start > 0 else "") + text[start:start + width] + ("..." if start + width < len(text) else "")

    def search_bm25_only(self, query, top_k=FINAL_TOP_K):
        """仅 BM25（论文对比用）。"""
        if not query or self.bm25 is None or not self.docs:
            return []
        q_tokens = self._tokenize(query)
        s = self.bm25.get_scores(q_tokens)
        idx = np.argsort(s)[::-1][:top_k]
        out = []
        for i in idx:
            if s[i] <= 0:
                continue
            d = self.docs[int(i)]
            out.append({"post_id": d["post_id"], "title": d["title"],
                        "category": d["category"], "score": round(float(s[i]), 4), "snippet": d["content"][:60]})
        return out

    def search_vector_only(self, query, top_k=FINAL_TOP_K):
        """仅向量（论文对比用）。"""
        if not query or self.index is None or not self.docs:
            return []
        import faiss
        qv = self._encode([query]).astype("float32")
        sem_scores, sem_idx = self.index.search(qv, min(top_k, len(self.docs)))
        out = []
        for idx, score in zip(sem_idx[0], sem_scores[0]):
            if idx < 0:
                continue
            d = self.docs[int(idx)]
            out.append({"post_id": d["post_id"], "title": d["title"],
                        "category": d["category"], "score": round(float(score), 4), "snippet": d["content"][:60]})
        return out


if __name__ == "__main__":
    e = SearchEngine()
    e.build_index()
    print("build done")

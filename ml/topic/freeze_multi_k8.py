"""冻结 Multi-Prototype K=8 为正式 Semantic 模块（topic_semantic_v1_multi_k8）。
构建每类 8 个 KMeans centroid，保存规范结构 + 元信息。
"""
import os, sys, io, json
import numpy as np
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from sklearn.cluster import KMeans

BASE = os.path.join(os.path.dirname(__file__), "..")
TRAIN = os.path.join(BASE, "data", "topic", "semantic_train.jsonl")
OUT_DIR = os.path.join(BASE, "data", "models", "topic_semantic_multi")
os.makedirs(OUT_DIR, exist_ok=True)
MODEL_NAME = "shibing624/text2vec-base-chinese"
LABELS = ["学业","恋爱","求职","游戏","家庭","心理","求助","找搭子","失物招领","市场","闲聊","生活"]
K = 8


def encode_texts(texts):
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer(MODEL_NAME)
    return np.array(m.encode(texts, normalize_embeddings=True))


def main():
    rows = [json.loads(l) for l in open(TRAIN, encoding='utf-8') if l.strip()]
    texts_by_cat = {}
    for r in rows:
        texts_by_cat.setdefault(r["label"], []).append(r["text"])

    centroids_by_cat = {}
    for cat in LABELS:
        embs = encode_texts(texts_by_cat.get(cat, []))
        km = KMeans(n_clusters=K, random_state=42, n_init=10)
        km.fit(embs)
        cents = km.cluster_centers_
        norms = np.linalg.norm(cents, axis=1, keepdims=True)
        cents = cents / np.maximum(norms, 1e-8)
        centroids_by_cat[cat] = cents
        print(f"{cat}: {cents.shape}")

    # 保存：按 LABELS 顺序堆叠，记录每类索引范围
    all_cents = np.concatenate([centroids_by_cat[c] for c in LABELS], axis=0)  # (96, 768)
    np.save(os.path.join(OUT_DIR, "centroids_k8_frozen.npy"), all_cents)

    offsets = {}
    for i, cat in enumerate(LABELS):
        offsets[cat] = [i * K, (i + 1) * K]

    meta = {
        "model_version": "topic_semantic_v1_multi_k8",
        "encoder": MODEL_NAME,
        "method": "multi_prototype_kmeans",
        "centroids_per_category": K,
        "categories": LABELS,
        "category_offsets": offsets,
        "semantic_train_samples": len(rows),
        "semantic_val_samples": 1200,
        "accuracy": 0.7633,
        "macro_f1": 0.7639,
    }
    with open(os.path.join(OUT_DIR, "centroid_meta_k8.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print("已冻结 topic_semantic_v1_multi_k8:")
    print("  centroids_k8_frozen.npy", all_cents.shape)
    print("  centroid_meta_k8.json")


if __name__ == "__main__":
    main()

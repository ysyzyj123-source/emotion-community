"""Multi-Prototype（KMeans 每类 5/8/10 个 centroid）语义分类 + 在冻结 semantic_val 评估。
text2vec 冻结；类别分数 = max(cosine(query, 该类别所有 centroid))。
"""
import os, sys, io, json
import numpy as np
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from sklearn.cluster import KMeans
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, classification_report, confusion_matrix

BASE = os.path.join(os.path.dirname(__file__), "..")
TRAIN = os.path.join(BASE, "data", "topic", "semantic_train.jsonl")
VAL = os.path.join(BASE, "data", "models", "semantic", "semantic_val.jsonl")
OUT_DIR = os.path.join(BASE, "data", "models", "topic_semantic_multi")
os.makedirs(OUT_DIR, exist_ok=True)

MODEL_NAME = "shibing624/text2vec-base-chinese"
LABELS = ["学业","恋爱","求职","游戏","家庭","心理","求助","找搭子","失物招领","市场","闲聊","生活"]


def encode_texts(texts):
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer(MODEL_NAME)
    embs = m.encode(texts, normalize_embeddings=True)
    return np.array(embs)


def build_centroids(train_rows, k):
    """每类 KMeans k个 centroid。返回 {cat: [k×768]} 和 cat_list。"""
    texts_by_cat = {}
    for r in train_rows:
        texts_by_cat.setdefault(r["label"], []).append(r["text"])
    cat_to_centroids = {}
    for cat in LABELS:
        texts = texts_by_cat.get(cat, [])
        embs = encode_texts(texts)  # 每类200条
        km = KMeans(n_clusters=k, random_state=42, n_init=10)
        km.fit(embs)
        cents = km.cluster_centers_
        # normalize centroid
        norms = np.linalg.norm(cents, axis=1, keepdims=True)
        cents = cents / np.maximum(norms, 1e-8)
        cat_to_centroids[cat] = cents
    return cat_to_centroids


def classify(emb, cat_to_centroids):
    """类别分数 = max(cosine(emb, 该类 centroids))。"""
    best_cat, best_score = None, -1.0
    scores = {}
    for cat, cents in cat_to_centroids.items():
        sims = cents @ emb  # normalized dot
        s = float(np.max(sims))
        scores[cat] = s
        if s > best_score:
            best_score = s; best_cat = cat
    order = sorted(scores.items(), key=lambda x: -x[1])
    return best_cat, best_score, order


def evaluate(k, cat_to_centroids, val_rows):
    y_true, y_pred = [], []
    top1s, gaps = [], []
    metas = []
    # 编码 val
    texts = [r["text"] for r in val_rows]
    # 分块编码避免超内存
    model_emb_all = encode_texts(texts)
    for i, r in enumerate(val_rows):
        emb = model_emb_all[i]
        best_cat, best_score, order = classify(emb, cat_to_centroids)
        y_true.append(r["label"]); y_pred.append(best_cat)
        s2 = order[1][1]
        top1s.append(best_score); gaps.append(best_score - s2)
        metas.append({"text": r["text"], "true": r["label"], "pred": best_cat,
                      "score": best_score, "top2": order[1][0], "gap": best_score - s2,
                      "difficulty": r.get("difficulty", "normal")})
    acc = accuracy_score(y_true, y_pred)
    mf1 = f1_score(y_true, y_pred, average="macro")
    print(f"\n===== KMeans centroids_per_class={k} =====")
    print(f"Accuracy={acc:.4f} Macro-F1={mf1:.4f}")
    # 关键类
    pr = precision_score(y_true, y_pred, labels=LABELS, average=None)
    rc = recall_score(y_true, y_pred, labels=LABELS, average=None)
    f1s = f1_score(y_true, y_pred, labels=LABELS, average=None)
    key = {"心理": "心理", "恋爱": "恋爱", "生活": "生活"}
    for i, l in enumerate(LABELS):
        if l in key:
            print(f"  {l}: P={pr[i]:.3f} R={rc[i]:.3f} F1={f1s[i]:.3f}")
    # difficulty
    for diff in ["normal","short","boundary","hard"]:
        sub = [m for m in metas if m["difficulty"] == diff]
        if sub:
            a = sum(1 for m in sub if m["true"]==m["pred"])/len(sub)
            print(f"  {diff} acc={a:.4f} (n={len(sub)})")
    print(f"  avg top1={np.mean(top1s):.4f} avg gap={np.mean(gaps):.4f}")
    for desc, cond in [("score<0.40", lambda m:m["score"]<0.40), ("gap<0.05", lambda m:m["gap"]<0.05)]:
        sub=[m for m in metas if cond(m)]
        if sub:
            print(f"  {desc} acc={sum(1 for m in sub if m['true']==m['pred'])/len(sub):.4f} (n={len(sub)})")
    return {"k": k, "accuracy": round(acc,4), "macro_f1": round(mf1,4)}


def main():
    train_rows = [json.loads(l) for l in open(TRAIN, encoding='utf-8') if l.strip()]
    val_rows = [json.loads(l) for l in open(VAL, encoding='utf-8') if l.strip()]
    print(f"semantic_train={len(train_rows)} semantic_val={len(val_rows)}(冻结)")

    results = []
    for k in [5, 8, 10]:
        cat_to_centroids = build_centroids(train_rows, k)
        res = evaluate(k, cat_to_centroids, val_rows)
        # 保存
        cents_all = np.array([np.concatenate([cat_to_centroids[c]] ) for c in LABELS]) # 仅示意, 实际按类保存
        np.save(os.path.join(OUT_DIR, f"centroids_k{k}.npy"), cents_all, allow_pickle=True)
        results.append(res)
    # 保存 meta + csv
    meta = {
        "encoder": MODEL_NAME, "embedding_dim": 768, "categories": 12,
        "train_samples": len(train_rows), "centroid_method": "KMeans",
        "random_state": 42, "n_init": 10,
    }
    with open(os.path.join(OUT_DIR, "centroid_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    with open(os.path.join(OUT_DIR, "experiment_results.csv"), "w", encoding="utf-8") as f:
        f.write("k,accuracy,macro_f1\n")
        for r in results:
            f.write(f"{r['k']},{r['accuracy']},{r['macro_f1']}\n")
    print("\n=== 三组结果 ===")
    for r in results:
        print(f"K={r['k']}: Accuracy={r['accuracy']} Macro-F1={r['macro_f1']}")


if __name__ == "__main__":
    main()

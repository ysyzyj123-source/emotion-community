"""Linear Semantic：text2vec 冻结 embedding + LogisticRegression 12 分类，在冻结 semantic_val 评估。"""
import os, sys, io, json
import numpy as np
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, classification_report, confusion_matrix

BASE = os.path.join(os.path.dirname(__file__), "..")
TRAIN = os.path.join(BASE, "data", "topic", "semantic_train.jsonl")
VAL = os.path.join(BASE, "data", "models", "semantic", "semantic_val.jsonl")
MODEL_NAME = "shibing624/text2vec-base-chinese"
LABELS = ["学业","恋爱","求职","游戏","家庭","心理","求助","找搭子","失物招领","市场","闲聊","生活"]


def encode_texts(texts):
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer(MODEL_NAME)
    return np.array(m.encode(texts, normalize_embeddings=True))


def main():
    train_rows = [json.loads(l) for l in open(TRAIN, encoding='utf-8') if l.strip()]
    val_rows = [json.loads(l) for l in open(VAL, encoding='utf-8') if l.strip()]
    print(f"train={len(train_rows)} val={len(val_rows)}(冻结)")

    X_tr = encode_texts([r["text"] for r in train_rows])
    y_tr = np.array([LABELS.index(r["label"]) for r in train_rows])
    X_va = encode_texts([r["text"] for r in val_rows])

    clf = LogisticRegression(max_iter=2000, C=1.0, class_weight=None,
                             solver="lbfgs", random_state=42)
    clf.fit(X_tr, y_tr)
    proba = clf.predict_proba(X_va)
    y_pred = clf.predict(X_va)
    y_true = np.array([LABELS.index(r["label"]) for r in val_rows])

    acc = accuracy_score(y_true, y_pred)
    mf1 = f1_score(y_true, y_pred, average="macro")
    print(f"\n===== Linear (frozen emb + LogisticRegression) =====")
    print(f"Accuracy={acc:.4f} Macro-F1={mf1:.4f}")

    pr = precision_score(y_true, y_pred, labels=range(12), average=None)
    rc = recall_score(y_true, y_pred, labels=range(12), average=None)
    f1s = f1_score(y_true, y_pred, labels=range(12), average=None)
    for i, l in enumerate(LABELS):
        if l in ("心理", "恋爱", "生活"):
            print(f"  {l}: P={pr[i]:.3f} R={rc[i]:.3f} F1={f1s[i]:.3f}")

    # difficulty（用训练时记录的 difficulty）
    metas = []
    for i, r in enumerate(val_rows):
        metas.append({"difficulty": r.get("difficulty", "normal"), "true": y_true[i], "pred": y_pred[i],
                      "conf": float(np.max(proba[i]))})
    for diff in ["normal", "short", "boundary", "hard"]:
        sub = [m for m in metas if m["difficulty"] == diff]
        if sub:
            a = sum(1 for m in sub if m["true"] == m["pred"]) / len(sub)
            print(f"  {diff} acc={a:.4f} (n={len(sub)})")
    # 低置信
    for desc, cond in [("conf<0.40", lambda m: m["conf"] < 0.40), ("conf<0.50", lambda m: m["conf"] < 0.50)]:
        sub = [m for m in metas if cond(m)]
        if sub:
            print(f"  {desc} acc={sum(1 for m in sub if m['true']==m['pred'])/len(sub):.4f} (n={len(sub)})")

    print(f"\nbaseline对比: Prototype v1=0.7068 | Multi K8=0.7639 | Linear={mf1:.4f}")


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""V5 数据准备：新校园 13400 → 分层 train/val；旧语料池 → 分层抽 4000。

输出目录：ml/sentiment/v5/data/
  new_train.jsonl / new_val.jsonl     新校园语料 9:1 分层切分（strata = sentiment×emergency）
  old_4000.jsonl                       旧语料池 upgrade/sentiment_train.jsonl 的 4000 条分层样本
统一字段：text, sentiment(0负/1正/2中), emergency(0正常/1关注/2紧急), valence,
          emergency_loss_mask, valence_loss_mask, source
"""
import os, json, collections
from sklearn.model_selection import train_test_split

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
NEW = os.path.normpath(os.path.join(HERE, "..", "..", "data", "类校园语料13400", "类校园语料13400.jsonl"))
OLD = os.path.normpath(os.path.join(HERE, "..", "..", "data", "upgrade", "sentiment_train.jsonl"))
SEED = 42

SMAP = {"negative": 0, "positive": 1, "neutral": 2, "负向": 0, "正向": 1, "中性": 2}
EMAP = {"normal": 0, "attention": 1, "urgent": 2, "正常": 0, "关注": 1, "紧急": 2}

def load(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

def norm_new(r):
    return {"text": r["text"], "sentiment": SMAP[r["sentiment"]], "emergency": EMAP[r["emergency"]],
            "valence": float(r["valence"]), "emergency_loss_mask": 1, "valence_loss_mask": 1,
            "source": "new_campus", "orig_id": r.get("id")}

def norm_old(r):
    s = r.get("sentiment")
    if s is None and "label" in r: s = r["label"]
    if isinstance(s, str): s = SMAP.get(s, 2)
    s = int(s) if s is not None else 2
    e = r.get("emergency")
    e = EMAP.get(e, 0) if isinstance(e, str) else (int(e) if e is not None else 0)
    v = r.get("valence")
    vmask = r.get("valence_loss_mask")
    if vmask is None: vmask = 1 if v is not None else 0
    emask = r.get("emergency_loss_mask")
    if emask is None: emask = 1
    return {"text": r["text"], "sentiment": s, "emergency": e, "valence": float(v) if v is not None else 0.0,
            "emergency_loss_mask": int(emask), "valence_loss_mask": int(vmask),
            "source": str(r.get("source") or "old_pool")}

def main():
    os.makedirs(OUT, exist_ok=True)
    new = [norm_new(r) for r in load(NEW)]
    assert len(new) == 13400
    strata = [f"{r['sentiment']}_{r['emergency']}" for r in new]
    print("new strata:", dict(collections.Counter(strata)))
    tr, va = train_test_split(new, test_size=0.1, random_state=SEED, stratify=strata)
    print("new split:", len(tr), len(va), "val strata:", dict(collections.Counter(f"{r['sentiment']}_{r['emergency']}" for r in va)))

    old = [norm_old(r) for r in load(OLD)]
    print("old pool:", len(old), "strata:", dict(collections.Counter(f"{r['sentiment']}_{r['emergency']}" for r in old)))
    ostrata = [f"{r['sentiment']}_{r['emergency']}" for r in old]
    otr, orest = train_test_split(old, train_size=4000, random_state=SEED, stratify=ostrata)
    assert len(otr) == 4000
    print("old 4000 strata:", dict(collections.Counter(f"{r['sentiment']}_{r['emergency']}" for r in otr)))
    print("old masks: emg0", sum(1 for r in otr if r["emergency_loss_mask"] == 0), "val0", sum(1 for r in otr if r["valence_loss_mask"] == 0))

    def dump(name, rows):
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    dump("new_train.jsonl", tr); dump("new_val.jsonl", va); dump("old_4000.jsonl", otr)
    # combined training sets used by variants
    dump("v5a_train.jsonl", tr)
    dump("v5a_val.jsonl", va)
    dump("v5b_train.jsonl", tr + otr)
    dump("v5b_val.jsonl", va)
    dump("v5c_train.jsonl", tr + otr)
    dump("v5c_val.jsonl", va)
    # summary
    meta = {"seed": SEED, "new_total": len(new), "val_size": len(va), "train_new": len(tr),
            "old_pool": len(old), "old_sample": len(otr),
            "old_strata": dict(collections.Counter(f"{r['sentiment']}_{r['emergency']}" for r in otr)),
            "new_val_strata": dict(collections.Counter(f"{r['sentiment']}_{r['emergency']}" for r in va))}
    json.dump(meta, open(os.path.join(OUT, "split_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved to", OUT)

if __name__ == "__main__":
    main()

"""Offline data audit and versioned splits. Python standard library only."""
import json
import random
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = DATA / "upgrade"


def key(row):
    return "".join(c for c in unicodedata.normalize("NFKC", row["text"]).casefold()
                   if c.isalnum())


def load(path):
    rows = [json.loads(line) for line in (DATA / (path + ".jsonl")).read_text(encoding="utf8").splitlines() if line.strip()]
    if not rows:
        raise ValueError(path)
    return rows


def save(name, rows):
    OUT.mkdir(exist_ok=True)
    (OUT / (name + ".jsonl")).write_text("".join(json.dumps(r, ensure_ascii=False)+"\n" for r in rows), encoding="utf8")


def unique(rows, seen):
    for row in rows:
        k = key(row)
        if k and k not in seen:
            seen.add(k)
            yield row


def check(parts):
    seen = set()
    for rows in parts:
        keys = {key(r) for r in rows}
        if not rows or "" in keys or seen & keys:
            raise ValueError("empty or leaked partition")
        seen.update(keys)


def check_reply(parts):
    check(parts)
    owners = {}
    for index,rows in enumerate(parts):
        for row in rows:
            if index and row["source"] == "weak_composed":
                raise ValueError("weak augmentation outside train")
            context = key({"text":row["context"]})
            for term in ("group:"+row["group"], "ctx:"+context if context else None):
                if term and owners.setdefault(term,index) != index:
                    raise ValueError("shared reply context/group")
            if "split" in row and row["split"] != ("train","val","test")[index]:
                raise ValueError("split mismatch")


def reply():
    train, val = [load("reply/reply_"+p) for p in ("train", "val")]
    texts = {r["text"] for r in train}
    print("V1 reply", len(train), len(texts), "validation overlap", sum(r["text"] in texts for r in val), "/", len(val))
    groups = defaultdict(list)
    for r in train + val:
        groups[key(r)].append(r)
    labels = defaultdict(list)
    for k, rows in sorted(groups.items()):
        if not k or len({r["label"] for r in rows}) > 1:
            continue
        row = dict(rows[0], context="", source="legacy_weak", group=k)
        for field in ("aggression", "sunshine"):
            row[field] = round(median(r[field] for r in rows), 4)
        labels[row["label"]].append(row)
    parts = [[], [], []]
    rng = random.Random(731)
    for rows in labels.values():
        rng.shuffle(rows)
        for i,r in enumerate(rows):
            parts[min(2, max(0, i % 10 - 7))].append(r)
    # 对话及同文异义例必须在同一分区，不能随机拆分。
    by_group = {}
    for r in load("reply/context_seed"):
        idx = ("train","val","test").index(r["split"])
        if by_group.setdefault(r["group"],idx) != idx or not r["context"].strip():
            raise ValueError(r["group"])
        parts[idx].append(r)
    from reply.augmentation import scenarios, augment
    for row in scenarios():
        parts[1 if row["split"] == "val" else 2].append(row)
    reserved = {key(r) for group in parts for r in group}
    extra = list(augment(load("sentiment/sentiment_hard_v3_multidomain"), key, reserved))
    check_reply([parts[0]+extra,parts[1],parts[2]])
    save("reply_augmented", parts[0]+extra)
    print("weak training only",len(extra))
    for p, rows in zip(("train","val","test"), parts):
        save("reply_"+p,rows)
        print("reply",p,len(rows),Counter(r["label"] for r in rows))


def sentiment():
    get = lambda p: load("sentiment/"+p)
    sources = [get(p) for p in ("sentiment_hard_v3_multidomain","real/campus_train",
                                  "synthetic/hard_train","synthetic/train","risk/risk_train")]
    # V3 权重继承了旧训练数据；保守排除整个候选池的匹配项。
    seen = {key(r) for rows in sources for r in rows}
    gold = list(unique(get("gold/gold_test_bert_v3"),seen))
    dev = list(unique(get("risk/risk_val")+get("synthetic/val"),seen))
    rng = random.Random(731)
    rng.shuffle(dev)
    buckets = defaultdict(list)
    for r in dev:
        if len(buckets[r["emergency"]]) < 300:
            buckets[r["emergency"]].append(r)
    if set(buckets) != {0,1,2}:
        raise ValueError("missing risk tier")
    dev = sum(buckets.values(),[])
    train = []
    seen = set()
    for rows,limit in zip(sources,(3000,523,3900,1800,1000)):
        rng.shuffle(rows)
        subset = list(unique(rows,seen))[:limit]
        for r in subset:
            r["valence_loss_mask"] = int(r.get("valence") is not None)
        train.extend(subset)
    rng.shuffle(train)
    check([train,dev,gold])
    for p,rows in zip(("train","val","gold"),(train,dev,gold)):
        save("sentiment_"+p,rows)
        print("sentiment",p,len(rows),Counter(r["emergency"] for r in rows))


if __name__ == "__main__":
    reply()
    sentiment()

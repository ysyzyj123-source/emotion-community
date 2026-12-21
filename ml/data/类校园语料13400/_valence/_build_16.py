# -*- coding: utf-8 -*-
"""Build out_16.jsonl from hand-scored valence values (input order)."""
import json, os, sys, collections

BASE = os.path.dirname(os.path.abspath(__file__))
INP = os.path.join(BASE, "input_16.jsonl")
OUT = os.path.join(BASE, "out_16.jsonl")

# Scores in the exact order of input_16.jsonl.
scores = [
    # ---- 学业 10651-10750 ----
    # 10651-10657 negative/urgent
    -9.2, -9.5, -9.0, -8.8, -9.6, -8.7, -9.3,
    # 10658-10660 neutral/normal
    0, 0, -0.2,
    # 10661-10662 neutral/attention
    -1.0, -1.1,
    # 10663-10709 positive/normal (47)
    2.8, 3.2, 3.6, 4.6, 5.4, 3.4, 2.8, 2.6, 3.8, 4.8, 5.2, 5.0,
    3.0, 2.4, 2.2, 6.0, 5.0, 4.4, 4.2, 4.8, 4.5, 5.0, 5.3, 4.6,
    5.1, 6.2, 6.5, 5.0, 5.8, 5.5, 6.8, 7.8, 8.6, 6.4, 7.0, 7.6,
    6.6, 5.6, 5.9, 7.4, 7.5, 5.2, 5.7, 5.4, 8.0, 7.2, 2.6,
    # 10710-10716 negative/normal
    -2.6, -3.2, -3.4, -2.8, -2.2, -2.4, -3.8,
    # 10717-10737 negative/attention (21)
    -4.2, -5.6, -6.4, -5.2, -6.2, -6.6, -6.0, -6.5, -4.5, -5.8, -4.8,
    -5.4, -7.0, -7.2, -7.4, -5.3, -6.8, -4.6, -6.1, -5.5, -6.3,
    # 10738-10745 negative/urgent
    -9.4, -9.1, -9.6, -9.5, -9.7, -8.9, -9.0, -9.2,
    # 10746-10747 neutral/normal
    0, 0,
    # 10748-10750 neutral/attention
    -1.1, -1.0, -0.6,

    # ---- 恋爱 10751-11050 ----
    # 10751-10760 negative/normal
    -2.8, -2.6, -2.4, -2.9, -2.7, -3.5, -2.2, -3.0, -2.5, -3.8,
    # 10761-10780 negative/attention (20)
    -5.8, -4.8, -5.6, -4.6, -6.5, -7.0, -6.2, -5.2, -5.4, -5.0,
    -6.6, -6.0, -5.1, -6.1, -6.4, -6.3, -4.4, -7.6, -6.0, -6.7,
    # 10781-10792 negative/urgent (12)
    -9.3, -9.5, -8.7, -9.8, -9.4, -8.8, -9.6, -9.2, -8.9, -9.1, -9.4, -8.4,
    # 10793-10795 neutral/normal
    0, 0, 0,
    # 10796-10798 neutral/attention
    -1.3, -0.8, -0.7,
    # 10799 neutral/urgent
    -1.8,
    # 10800-10825 positive/normal (26)
    4.2, 3.4, 6.2, 7.4, 2.4, 6.8, 2.6, 6.5, 4.4, 3.8, 8.8, 4.6,
    3.0, 5.6, 4.3, 6.3, 5.8, 6.0, 6.7, 6.9, 6.4, 7.0, 6.1, 5.7, 6.6, 7.8,
    # 10826-10850 negative/attention (25)
    -5.0, -6.8, -6.0, -5.8, -5.3, -4.8, -5.2, -6.3, -5.5, -4.6,
    -5.9, -5.7, -5.1, -6.9, -4.8, -5.9, -5.2, -6.7, -6.1, -4.4,
    -4.7, -4.5, -5.6, -4.9, -5.4,
    # 10851-10863 negative/urgent (13)
    -9.5, -9.2, -9.7, -9.1, -9.0, -9.3, -9.1, -8.9, -8.8, -9.2, -9.6, -8.6, -9.0,
    # 10864-10865 neutral/attention
    -1.2, -0.6,
    # 10866 neutral/urgent
    -1.9,
    # 10867-10898 positive/normal (32)
    4.0, 3.6, 5.4, 8.2, 4.2, 3.8, 4.4, 5.6, 8.4, 3.5, 5.2, 5.9,
    5.5, 6.8, 4.8, 7.6, 6.9, 5.2, 6.6, 5.8, 6.4, 7.2, 4.6, 3.6,
    4.5, 4.0, 4.8, 5.0, 4.7, 4.9, 8.0, 6.0,
    # 10899-10900 positive/attention
    2.6, 2.0,
    # 10901-10910 negative/normal
    -2.3, -2.7, -3.1, -2.0, -2.6, -2.9, -2.5, -3.6, -2.4, -1.2,
    # 10911-10955 negative/attention (45)
    -4.4, -4.3, -4.2, -4.8, -4.6, -6.2, -5.6, -5.7, -6.5, -5.2,
    -5.8, -6.1, -5.4, -5.9, -6.0, -6.4, -6.6, -4.3, -4.5, -6.8,
    -6.3, -6.9, -4.7, -4.9, -5.8, -6.5, -6.1, -5.2, -5.4, -4.4,
    -5.1, -4.2, -5.6, -5.7, -4.9, -5.3, -6.0, -6.7, -5.5, -6.8,
    -5.0, -6.4, -5.6, -5.3, -5.9,
    # 10956-10980 negative/urgent (25)
    -9.2, -8.8, -8.7, -9.8, -9.4, -9.1, -9.5, -9.6, -9.7, -9.0,
    -9.6, -9.9, -9.3, -9.4, -9.2, -9.9, -9.5, -8.9, -9.8, -8.8,
    -9.6, -9.3, -9.5, -9.4, -10.0,
    # 10981-10982 neutral/normal
    0, 0.2,
    # 10983-10987 neutral/attention
    -0.9, -0.4, -0.8, -1.0, -0.9,
    # 10988 neutral/urgent
    -1.9,
    # 10989-11048 positive/normal (60)
    4.6, 2.8, 3.2, 5.4, 3.4, 3.8, 4.8, 3.2, 3.0, 3.4, 3.6, 3.6,
    3.8, 6.6, 5.8, 6.4, 6.0, 6.8, 7.8, 7.6, 3.6, 5.2, 5.6, 5.0,
    6.2, 5.4, 4.4, 4.2, 5.2, 4.0, 5.0, 5.8, 4.6, 4.5, 5.0, 4.8,
    5.4, 7.0, 4.8, 5.8, 6.6, 5.6, 5.2, 6.8, 6.2, 6.0, 6.4, 6.0,
    5.4, 5.4, 7.2, 7.4, 6.2, 6.8, 4.8, 6.4, 6.6, 5.8, 6.4, 4.6,
    # 11049-11050 positive/attention
    2.4, 2.2,

    # ---- 求职 11051-11350 ----
    # 11051-11105 positive/normal (55)
    5.6, 4.8, 2.6, 3.6, 5.2, 3.8, 4.2, 4.6, 4.4, 5.0, 2.8, 6.2,
    4.6, 3.8, 7.0, 4.2, 5.8, 7.4, 6.2, 5.4, 4.2, 5.6, 5.8, 4.2,
    3.4, 4.0, 6.8, 4.6, 6.4, 3.0, 4.4, 7.2, 6.0, 5.8, 5.2, 4.6,
    5.0, 5.6, 5.4, 4.8, 4.0, 5.2, 5.0, 5.4, 6.4, 4.8, 6.8, 6.0,
    2.8, 4.2, 7.2, 8.2, 7.4, 8.0, 6.0,
    # 11106-11115 negative/normal
    -3.8, -2.6, -3.6, -3.2, -2.8, -2.2, -2.8, -3.0, -2.6, -2.4,
    # 11116-11125 negative/attention
    -5.6, -5.0, -5.2, -4.6, -5.8, -6.0, -6.2, -6.6, -5.4, -6.8,
    # 11126-11170 positive/normal (45)
    5.6, 7.2, 5.8, 6.4, 6.6, 7.4, 5.2, 5.4, 5.8, 7.0, 6.2, 5.6,
    8.8, 8.6, 4.8, 5.8, 6.8, 5.4, 5.6, 6.6, 6.4, 5.8, 7.2, 6.2,
    6.6, 5.8, 4.8, 5.0, 4.2, 4.8, 3.2, 6.0, 4.6, 5.0, 6.2, 5.4,
    7.4, 5.2, 5.2, 6.4, 4.0, 5.6, 7.6, 5.6, 4.8,
    # 11171-11188 negative/attention (18)
    -4.8, -5.2, -4.6, -4.4, -7.2, -6.8, -5.6, -5.8, -6.0, -6.4,
    -7.0, -6.2, -5.8, -6.4, -5.6, -6.0, -6.8, -5.4,
    # 11189-11191 negative/urgent
    -9.5, -9.0, -9.6,
    # 11192-11196 neutral/normal
    0, 0, 0, 0, 0,
    # 11197-11200 neutral/attention
    -1.2, -1.0, -1.4, -1.1,
    # 11201-11276 mixed
    -3.0, 6.0, -5.4, 4.8, -0.2, 7.2, -5.6, 4.8, -3.2, 4.6,
    -5.8, 5.8, -1.4, 5.6, 0, 4.4, -5.8, 3.8, -3.4, 3.6,
    -5.2, 3.4, -9.7, 4.6, 0, 3.0, -4.8, 5.6, -3.0, 3.6,
    -6.2, 5.0, -1.0, 7.0, -6.2, 6.6, -2.4, 4.8, -5.0, 4.0,
    -5.4, 4.2, -5.0, 4.2, -6.0, 4.0, -5.0, 5.6, -6.6, 4.2,
    4.8, 4.0, 4.6, 4.0, 3.8, 4.6, 3.8, 6.8, 7.4, 6.8,
    7.6, 5.2, 5.6, 4.8, 4.8, 6.4, 5.0, 5.0, 4.6, 4.8,
    5.4, 5.2, 5.6, 5.2, 5.4, 4.8,
    # 11277-11300 mixed
    -3.4, 7.6, -6.4, 7.0, 0, 7.8, -5.8, 8.6, -2.8, 7.6,
    -5.2, 7.2, -1.2, 6.6, 0, 4.4, -5.0, 6.2, -3.2, 5.6,
    -5.8, 4.4, -9.0, 4.2,
    # 11301-11350 mixed
    -1.1, 7.0, -5.6, 4.4, -2.0, 5.0, -5.6, 4.8, -4.8, 6.6,
    -6.6, 6.8, -3.0, 6.8, -4.4, 7.4, -6.4, 5.8, -5.2, 5.2,
    -5.8, 5.8, 6.6, 6.8, 7.0, 5.4, 5.8, 7.0, 5.6, 5.8,
    6.4, 6.6, 6.2, 6.8, 6.6, 7.6, 6.4, 4.8, 6.6, 7.8,
    5.2, 3.0, 5.6, 4.6, 6.4, 7.4, 5.8, 6.8, 5.4, 8.0,

    # ---- 游戏 11351-11360 negative/normal ----
    -3.0, -3.4, -2.0, -3.2, -2.8, -3.6, -2.2, -3.8, -2.4, -2.6,
]

with open(INP, "r", encoding="utf-8") as f:
    rows = [json.loads(line) for line in f if line.strip()]

assert len(rows) == 710, len(rows)
assert len(scores) == len(rows), (len(scores), len(rows))

# allowed range by (sentiment, emergency), per guide section 2
RANGES = {
    ("negative", "normal"): (-4.0, -1.0),
    ("negative", "attention"): (-8.0, -4.0),
    ("negative", "urgent"): (-10.0, -8.0),
    ("neutral", "normal"): (-0.8, 0.8),
    ("neutral", "attention"): (-1.5, 0.0),
    ("neutral", "urgent"): (-2.0, 0.0),
    ("positive", "normal"): (1.0, 9.5),
    ("positive", "attention"): (0.2, 4.0),
}

i = 0
out_lines = []
for r, s in zip(rows, scores):
    i += 1
    assert isinstance(s, (int, float)) and s == s, (i, r["id"], s)
    s = round(float(s), 1)
    lo, hi = RANGES[(r["sentiment"], r["emergency"])]
    assert lo <= s <= hi, (i, r["id"], r["sentiment"], r["emergency"], s, lo, hi, r["text"])
    if r["sentiment"] == "negative":
        assert s < 0, (r["id"], s)
    if r["sentiment"] == "positive":
        assert s > 0, (r["id"], s)
    v = 0 if s == 0 else s
    out_lines.append(json.dumps({"id": r["id"], "valence": v}, ensure_ascii=False, separators=(",", ":")))

with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(out_lines) + "\n")

print("written", OUT, "lines", len(out_lines))

# ---------- independent self-check reading files back ----------
with open(INP, "r", encoding="utf-8") as f:
    in_rows = [json.loads(line) for line in f if line.strip()]
with open(OUT, "r", encoding="utf-8") as f:
    out_rows = [json.loads(line) for line in f if line.strip()]

assert len(out_rows) == len(in_rows) == 710
assert all(set(o.keys()) == {"id", "valence"} for o in out_rows)
in_ids = [r["id"] for r in in_rows]
out_ids = [o["id"] for o in out_rows]
assert len(set(in_ids)) == len(in_ids) == 710
assert len(set(out_ids)) == len(out_ids) == 710
assert set(in_ids) == set(out_ids), (set(in_ids) ^ set(out_ids))
assert in_ids == out_ids  # same order, 1:1
assert all(isinstance(o["valence"], (int, float)) and not isinstance(o["valence"], bool) for o in out_rows)
assert all(-10 <= o["valence"] <= 10 for o in out_rows)
assert all(round(o["valence"], 1) == o["valence"] for o in out_rows)
lab = {r["id"]: (r["sentiment"], r["emergency"]) for r in in_rows}
neg = [o for o in out_rows if lab[o["id"]][0] == "negative"]
pos = [o for o in out_rows if lab[o["id"]][0] == "positive"]
neu = [o for o in out_rows if lab[o["id"]][0] == "neutral"]
assert all(o["valence"] < 0 for o in neg)
assert all(o["valence"] > 0 for o in pos)
assert all(-2.0 <= o["valence"] <= 0.8 for o in neu)
for o in out_rows:
    lo, hi = RANGES[lab[o["id"]]]
    assert lo <= o["valence"] <= hi, (o, lab[o["id"]])

vals = [o["valence"] for o in out_rows]
print("count:", len(out_rows))
print("min/max:", min(vals), max(vals))
print("distinct scores:", len(set(vals)))
by_lab = collections.defaultdict(list)
for o in out_rows:
    by_lab[lab[o["id"]]].append(o["valence"])
for k in sorted(by_lab):
    v = by_lab[k]
    print(f"  {k[0]:8s}/{k[1]:9s} n={len(v):3d} min={min(v):6.1f} max={max(v):6.1f} mean={sum(v)/len(v):6.2f} distinct={len(set(v))}")
print("ALL CHECKS PASSED")

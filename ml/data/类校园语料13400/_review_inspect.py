import json,glob,os,random,collections
h=r"D:\毕设\代码\ml\data\类校园语料13400\_urgent_review"
inp={}; out={}
for k in range(1,7):
    for l in open(os.path.join(h,f"urgent_input_{k}.jsonl"),encoding="utf-8"):
        if l.strip(): o=json.loads(l); inp[o["rid"]]=o
    for l in open(os.path.join(h,f"review_out_{k}.jsonl"),encoding="utf-8"):
        if l.strip(): o=json.loads(l); out[o["rid"]]=o
print("review rows:",len(out), "verdicts:",collections.Counter(x["verdict"] for x in out.values()))
att=[r for r,o in out.items() if o["verdict"]=="attention"]
r=random.Random(1)
print("=== attention verdict samples ===")
for rid in r.sample(att,15):
    print(f"[{inp[rid]['category']}] {inp[rid]['text'][:100]} || {out[rid]['note'][:60]}")
print("=== flag ===")
for rid,o in out.items():
    if o["verdict"]=="flag": print(rid, inp[rid]["text"], o["note"])
print("=== pass samples ===")
for rid in r.sample([r for r,o in out.items() if o["verdict"]=="pass"],6):
    print(f"[{inp[rid]['category']}] {inp[rid]['text'][:100]}")

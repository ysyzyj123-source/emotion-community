import json,os,collections
h=r"D:\毕设\代码\ml\data\类校园语料13400\_urgent_review"
inp={}; out={}
for k in range(1,7):
    for l in open(os.path.join(h,f"urgent_input_{k}.jsonl"),encoding="utf-8"):
        if l.strip(): o=json.loads(l); inp[o["rid"]]=o
    for l in open(os.path.join(h,f"review_out_{k}.jsonl"),encoding="utf-8"):
        if l.strip(): o=json.loads(l); out[o["rid"]]=o
c=collections.Counter()
for rid,o in out.items():
    if o["verdict"]=="attention":
        f=tuple(sorted(inp[rid].get("features",[])))
        c[f]+=1
print("attention verdict feature combos:",c.most_common(15))
print("of 132 attention verdict, implicit_risk count:",sum(1 for rid,o in out.items() if o["verdict"]=="attention" and "implicit_risk" in inp[rid].get("features",[])))
print("all urgent implicit_risk count:",sum(1 for r in inp.values() if "implicit_risk" in r.get("features",[])))
print("pass verdict implicit_risk:",sum(1 for rid,o in out.items() if o["verdict"]=="pass" and "implicit_risk" in inp[rid].get("features",[])))
print("by category attention verdict:",collections.Counter(inp[rid]["category"] for rid,o in out.items() if o["verdict"]=="attention"))
print("by category total:",collections.Counter(v["category"] for v in inp.values()))

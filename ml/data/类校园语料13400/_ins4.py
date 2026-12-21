import json,os
h=r"D:\毕设\代码\ml\data\类校园语料13400\_urgent_review"
spec={json.loads(l)["rid"]:json.loads(l) for l in open(os.path.join(h,"replacement_spec_expand.jsonl"),encoding="utf-8")}
repl={}
for g in "ABC":
    for l in open(os.path.join(h,f"replacement_out_{g}.jsonl"),encoding="utf-8"):
        if l.strip(): o=json.loads(l); repl[o["rid"]]=o["text"]
out={}
for k in (1,2):
    for l in open(os.path.join(h,f"replacement_review_out_{k}.jsonl"),encoding="utf-8"):
        if l.strip(): o=json.loads(l); out[o["rid"]]=o
for rid in [11,12,13,39]:
    print(rid, "|",spec[rid]["category"],spec[rid]["features"],"|",out[rid]["verdict"],"|",out[rid]["note"])
    print("   TEXT:",repl[rid])

import json,os,collections
h=r"D:\毕设\代码\ml\data\类校园语料13400\_urgent_review"
inp={}; out={}
for k in range(1,6):
    for l in open(os.path.join(h,f"urgent_input_{k}.jsonl"),encoding="utf-8"):
        if l.strip(): o=json.loads(l); inp[o["rid"]]=o
    for l in open(os.path.join(h,f"review_out_{k}.jsonl"),encoding="utf-8"):
        if l.strip(): o=json.loads(l); out[o["rid"]]=o
bad=[r for r in inp if out[r]["verdict"]!="pass"]
print("expand bad:",len(bad))
print("by cat:",dict(collections.Counter(inp[r]["category"] for r in bad)))
print("by cat x features:")
for c in sorted(set(inp[r]["category"] for r in bad)):
    cs=collections.Counter(tuple(sorted(inp[r]["features"])) for r in bad if inp[r]["category"]==c)
    print(" ",c,dict(cs))
# write spec
with open(os.path.join(h,"replacement_spec_expand.jsonl"),"w",encoding="utf-8") as f:
    for i,r in enumerate(bad,1):
        o=inp[r]; f.write(json.dumps({"rid":r,"new_id":f"R{i:03d}","category":o["category"],"sentiment":o["sentiment"],"features":o["features"],"shard":o["shard"]},ensure_ascii=False)+"\n")
print("wrote replacement_spec_expand.jsonl")

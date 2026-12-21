import json,os,collections
h=r"D:\毕设\代码\ml\data\类校园语料13400\_urgent_review"
inp={}; out={}
for k in range(1,7):
    for l in open(os.path.join(h,f"urgent_input_{k}.jsonl"),encoding="utf-8"):
        if l.strip(): o=json.loads(l); inp[o["rid"]]=o
    for l in open(os.path.join(h,f"review_out_{k}.jsonl"),encoding="utf-8"):
        if l.strip(): o=json.loads(l); out[o["rid"]]=o
bad=[rid for rid,o in out.items() if o["verdict"]!="pass"]
print("to replace:",len(bad))
print("cat:",dict(collections.Counter(inp[r]["category"] for r in bad)))
print("sent:",dict(collections.Counter(inp[r]["sentiment"] for r in bad)))
print("feat:",dict(collections.Counter(tuple(sorted(inp[r]["features"])) for r in bad)))
print("shard:",dict(collections.Counter(inp[r]["shard"] for r in bad)))
# write needed file
with open(os.path.join(h,"replacement_needed.jsonl"),"w",encoding="utf-8") as f:
    for r in bad:
        o=inp[r]; f.write(json.dumps({"rid":r,"category":o["category"],"sentiment":o["sentiment"],"features":o["features"],"shard":o["shard"],"old_text":o["text"],"verdict":out[r]["verdict"]},ensure_ascii=False)+"\n")
print("wrote replacement_needed.jsonl")

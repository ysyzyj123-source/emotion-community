import json,os,random
h=r"D:\毕设\代码\ml\data\类校园语料13400\_urgent_review"
spec={json.loads(l)["rid"]:json.loads(l) for l in open(os.path.join(h,"replacement_spec_expand.jsonl"),encoding="utf-8")}
repl={}
for g in "ABC":
    for l in open(os.path.join(h,f"replacement_out_{g}.jsonl"),encoding="utf-8"):
        if l.strip(): o=json.loads(l); repl[o["rid"]]=o["text"]
print("replacements:",len(repl),"spec:",len(spec),"missing",set(spec)-set(repl))
print("dups:",len(repl)-len(set(repl.values())))
r=random.Random(3)
for rid in r.sample(list(repl),16):
    s=spec[rid]; print(f"[{s['category']}] feat={s['features']} | {repl[rid][:110]}")
# make review inputs split 66/65
items=[(rid,repl[rid],spec[rid]) for rid in repl]
for k in range(2):
    part=items[k*66:(k+1)*66]
    with open(os.path.join(h,f"replacement_review_input_{k+1}.jsonl"),"w",encoding="utf-8") as f:
        for rid,t,s in part: f.write(json.dumps({"rid":rid,"text":t,"category":s["category"],"sentiment":s["sentiment"],"features":s["features"]},ensure_ascii=False)+"\n")
    print("review input",k+1,len(part))

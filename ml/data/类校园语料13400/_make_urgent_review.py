import json,glob,os
h=r"D:\毕设\代码\ml\data\类校园语料13400"
rows=[]
for f in sorted(glob.glob(os.path.join(h,"_expand3000","E*.part*.jsonl"))):
    for i,l in enumerate(open(f,encoding="utf-8-sig")):
        if l.strip():
            o=json.loads(l); o["_src"]=os.path.basename(f); o["_line"]=i+1; rows.append(o)
urg=[r for r in rows if r["emergency"]=="urgent"]
print("urgent:",len(urg))
os.makedirs(os.path.join(h,"_urgent_review"),exist_ok=True)
for k in range(5):
    part=urg[k*90:(k+1)*90]
    out=os.path.join(h,"_urgent_review",f"urgent_input_{k+1}.jsonl")
    with open(out,"w",encoding="utf-8") as fh:
        for j,r in enumerate(part):
            fh.write(json.dumps({"rid":k*90+j+1,"text":r["text"],"category":r["category"],"sentiment":r["sentiment"],"features":r.get("features",[]),"shard":r["_src"]},ensure_ascii=False)+"\n")
    print(out,len(part))

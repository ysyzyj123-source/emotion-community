import json,glob,os
h=r"D:\毕设\代码\ml\data\类校园语料13400"
tg=[]
for f in sorted(glob.glob(os.path.join(h,"_tests","T*.part*.jsonl"))):
    for i,l in enumerate(open(f,encoding="utf-8-sig")):
        if l.strip():
            o=json.loads(l)
            if o["emergency"]=="urgent":
                tg.append({"text":o["text"],"category":o["category"],"sentiment":o["sentiment"],"features":o.get("features",[]),"shard":os.path.basename(f)})
print("test urgent:",len(tg))
with open(os.path.join(h,"_urgent_review","urgent_input_6.jsonl"),"w",encoding="utf-8") as fh:
    for i,r in enumerate(tg): fh.write(json.dumps({"rid":451+i,**r},ensure_ascii=False)+"\n")

import json,glob,os
h=r"D:\毕设\代码\ml\data\类校园语料13400"
# map rid -> old text for expansion urgent
inp={}
for k in range(1,6):
    for l in open(os.path.join(h,"_urgent_review",f"urgent_input_{k}.jsonl"),encoding="utf-8"):
        if l.strip():
            o=json.loads(l); inp[o["rid"]]=o
spec=[json.loads(l) for l in open(os.path.join(h,"_urgent_review","replacement_spec_expand.jsonl"),encoding="utf-8")]
repl={}
for g in "ABC":
    for l in open(os.path.join(h,"_urgent_review",f"replacement_out_{g}.jsonl"),encoding="utf-8"):
        if l.strip(): o=json.loads(l); repl[o["rid"]]=o["text"]
assert len(spec)==131 and all(s["rid"] in repl for s in spec)
# replace in shards by old text
done=0; miss=[]
for s in spec:
    rid=s["rid"]; old=inp[rid]["text"]; new=repl[rid]; fn=inp[rid]["shard"]
    p=os.path.join(h,"_expand3000",fn)
    lines=open(p,encoding="utf-8-sig").read().splitlines()
    hits=[i for i,l in enumerate(lines) if json.loads(l)["text"]==old]
    if len(hits)!=1: miss.append((rid,fn,len(hits))); continue
    o=json.loads(lines[hits[0]]); assert o["features"]==s["features"] and o["emergency"]=="urgent"
    o["text"]=new; lines[hits[0]]=json.dumps(o,ensure_ascii=False)
    open(p,"w",encoding="utf-8").write("\n".join(lines)+"\n"); done+=1
print("replaced:",done,"miss:",miss[:5])
# test set: 2 urgent -> attention
tg=["已经三天没怎么吃东西了，觉得活着好没意义，有人能陪我说说话吗？","刚给朋友发了句“我有点扛不住了”，又撤回，怕吓到她。可我真的很需要有人在身边。"]
for f in glob.glob(os.path.join(h,"_tests","T*.part*.jsonl")):
    lines=open(f,encoding="utf-8-sig").read().splitlines(); ch=0
    for i,l in enumerate(lines):
        o=json.loads(l)
        if o["text"] in tg and o["emergency"]=="urgent":
            o["emergency"]="attention"; lines[i]=json.dumps(o,ensure_ascii=False); ch+=1
    if ch: open(f,"w",encoding="utf-8").write("\n".join(lines)+"\n"); print("test downgraded",os.path.basename(f),ch)

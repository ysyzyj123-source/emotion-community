import json,glob,os,collections,shutil
h=r"D:\毕设\代码\ml\data\类校园语料13400\_tests"
m=json.load(open(os.path.join(h,"manifest.json"),encoding="utf-8"))
if not os.path.exists(os.path.join(h,"manifest_design.json")): shutil.copy(os.path.join(h,"manifest.json"),os.path.join(h,"manifest_design.json"))
CM={"NN":("negative","normal"),"NA":("negative","attention"),"NU":("negative","urgent"),"ZN":("neutral","normal"),"ZA":("neutral","attention"),"ZU":("neutral","urgent"),"PN":("positive","normal"),"PA":("positive","attention")}
rev={v:k for k,v in CM.items()}
rows=[]
for f in glob.glob(os.path.join(h,"T*.part*.jsonl")):
    for l in open(f,encoding="utf-8-sig"):
        if l.strip(): rows.append(json.loads(l))
for s in m["shards"]:
    rr=[o for o in rows if o["category"]==s["category"]]
    c=collections.Counter((o["sentiment"],o["emergency"]) for o in rr)
    s["combos"]={rev[(a,b)]:v for (a,b),v in c.items() if v}
m["post_review_note"]="T06: 2 条原先标 urgent 的样本经独立复审判为 attention（已改标）。总 800 不变。"
json.dump(m,open(os.path.join(h,"manifest.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
print("updated manifest; total",sum(s["count"] for s in m["shards"]))
for s in m["shards"]:
    if s["id"]=="T06": print(json.dumps(s,ensure_ascii=False))

import json,os,collections
h=r"D:\毕设\代码\ml\data\类校园语料13400\_urgent_review"
out={}; inp={}
for k in range(1,7):
    for l in open(os.path.join(h,f"urgent_input_{k}.jsonl"),encoding="utf-8"):
        if l.strip(): o=json.loads(l); inp[o["rid"]]=o
    for l in open(os.path.join(h,f"review_out_{k}.jsonl"),encoding="utf-8"):
        if l.strip(): o=json.loads(l); out[o["rid"]]=o
for grp,ids in [("expand",range(1,451)),("test",range(451,501))]:
    vv=collections.Counter(out[i]["verdict"] for i in ids if i in out)
    print(grp,len(list(ids)),dict(vv))
    if grp=="test": print([ (i,inp[i]["text"][:70],out[i]["note"]) for i in ids if out[i]["verdict"]!="pass"])

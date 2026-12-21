import json,collections,statistics
h=r"D:\毕设\代码\ml\data\类校园语料13400"
for fn in ["类校园语料13400.jsonl","独立测试集800.jsonl"]:
    rs=[json.loads(l) for l in open(h+"\\"+fn,encoding="utf-8")]
    print("\n==",fn)
    for s in ["negative","neutral","positive"]:
        v=[r["valence"] for r in rs if r["sentiment"]==s]
        print(s,len(v),"mean %.2f min %.1f max %.1f"%(sum(v)/len(v),min(v),max(v)))
    for e in ["normal","attention","urgent"]:
        v=[r["valence"] for r in rs if r["sentiment"]=="negative" and r["emergency"]==e]
        print("neg",e,len(v),"mean %.2f"%(sum(v)/len(v)))
    print("zero count",sum(1 for r in rs if r["valence"]==0),"unique",len(set(r["valence"] for r in rs)))

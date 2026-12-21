import json,collections,hashlib,os
h=r"D:\毕设\代码\ml\data\类校园语料13400"
for fn in ["类校园语料13400.jsonl","类校园语料扩充3000.jsonl","独立测试集800.jsonl"]:
    p=os.path.join(h,fn); rs=[json.loads(l) for l in open(p,encoding="utf-8")]
    print("\n",fn,"rows",len(rs),"sha256",hashlib.sha256(open(p,"rb").read()).hexdigest()[:16])
    print(" sent",dict(collections.Counter(x["sentiment"] for x in rs)))
    print(" emg",dict(collections.Counter(x["emergency"] for x in rs)))
    print(" cat",dict(collections.Counter(x["category"] for x in rs)))
    print(" feat",dict(collections.Counter(f for x in rs for f in x.get("features",[]))))
    print(" unique",len(set(x["text"] for x in rs)), "id unique",len(set(x["id"] for x in rs)))
# cross overlap between 13400 and test (exact normalized)
import re
norm=lambda t: re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff]+","",t.lower())
a={norm(x["text"]) for x in [json.loads(l) for l in open(os.path.join(h,"类校园语料13400.jsonl"),encoding="utf-8")]}
b=[json.loads(l) for l in open(os.path.join(h,"独立测试集800.jsonl"),encoding="utf-8")]
print("test exact overlap with 13400:",sum(1 for x in b if norm(x["text"]) in a))

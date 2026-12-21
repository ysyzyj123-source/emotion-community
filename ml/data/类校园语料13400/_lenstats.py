import json,collections,statistics
h=r"D:\毕设\代码\ml\data\类校园语料13400"
for fn in ["类校园语料13400.jsonl","独立测试集800.jsonl"]:
    rs=[json.loads(l) for l in open(h+"\\"+fn,encoding="utf-8")]
    ls=[len(x["text"]) for x in rs]
    print(fn,len(rs),min(ls),max(ls),round(sum(ls)/len(ls),1),statistics.median(ls),collections.Counter("<=15" if x<=15 else "16-35" if x<=35 else "36-70" if x<=70 else ">70" for x in ls))
    print("prefix4",collections.Counter(x["text"][:4] for x in rs).most_common(8))
    print("suffix4",collections.Counter(x["text"][-4:] for x in rs).most_common(5))
print("total chars:",sum(len(x["text"]) for x in [json.loads(l) for l in open(h+r"\类校园语料13400.jsonl",encoding="utf-8")]))

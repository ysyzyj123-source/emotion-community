import json,glob,os
h=r"D:\毕设\代码\ml\data\类校园语料13400\_tests"
edits={("T04.part1.jsonl",16):"新版本的地图什么时候开放啊？",
("T06.part1.jsonl",5):"早八连上五天，我人已经麻了，坐在教室都能原地睡着。",
("T07.part1.jsonl",18):"室友已经两天几乎没吃东西了，问她只说没胃口，我该不该告诉辅导员？"}
alltexts=[]
for f in glob.glob(os.path.join(h,"T*.part*.jsonl")):
    for l in open(f,encoding="utf-8-sig"):
        if l.strip(): alltexts.append(json.loads(l)["text"])
for v in edits.values(): print("exists?",v in alltexts,v)
for (fn,ln),new in edits.items():
    p=os.path.join(h,fn); lines=open(p,encoding="utf-8-sig").read().splitlines()
    o=json.loads(lines[ln-1]); old=o["text"]; o["text"]=new; lines[ln-1]=json.dumps(o,ensure_ascii=False)
    open(p,"w",encoding="utf-8").write("\n".join(lines)+"\n")
    print(fn,ln,"OLD:",old[:40],"-> NEW:",new[:50],"|",o["category"],o["sentiment"],o["emergency"],o["features"])

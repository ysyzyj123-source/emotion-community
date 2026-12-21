import json,glob,os,random
h=r"D:\毕设\代码\ml\data\类校园语料13400\_tests"
rows=[]
for f in glob.glob(os.path.join(h,"T*.part*.jsonl")):
    for l in open(f,encoding="utf-8-sig"):
        if l.strip(): rows.append(json.loads(l))
r=random.Random(20261222)
for i,o in enumerate(r.sample(rows,26),1):
    print(f"{i:2d}. [{o['category']}] {o['sentiment']}/{o['emergency']} | {o['text'][:105]} | {o['features']}")

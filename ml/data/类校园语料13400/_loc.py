import json,glob,os
h=r"D:\毕设\代码\ml\data\类校园语料13400\_tests"
ts=["新赛季什么时候开？","早八，困到灵魂出窍。","室友两天没吃东西，我有点担心。"]
for f in sorted(glob.glob(os.path.join(h,"T*.part*.jsonl"))):
    for i,l in enumerate(open(f,encoding="utf-8-sig")):
        if l.strip():
            o=json.loads(l)
            if o["text"] in ts: print(os.path.basename(f), i+1, json.dumps(o,ensure_ascii=False))

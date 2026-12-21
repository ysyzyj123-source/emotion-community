import json
m=json.load(open(r"D:\毕设\代码\ml\data\类校园语料13400\_expand3000\manifest.json",encoding="utf-8"))
s=[x for x in m["shards"] if x["id"]=="E11"][0]
print(json.dumps(s,ensure_ascii=False))

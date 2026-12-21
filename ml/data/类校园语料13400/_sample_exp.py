import json,glob,os,random
h=r"D:\毕设\代码\ml\data\类校园语料13400\_expand3000"
rows=[]
for f in glob.glob(os.path.join(h,"E*.part*.jsonl")):
    for l in open(f,encoding="utf-8-sig"):
        if l.strip(): rows.append(json.loads(l))
r=random.Random(5)
print("=== ZA neutral+attention ===")
for o in r.sample([x for x in rows if x["sentiment"]=="neutral" and x["emergency"]=="attention"],8): print(f"[{o['category']}] {o['text'][:90]} | {o['features']}")
print("=== ZU neutral+urgent (all 20) ===")
for o in [x for x in rows if x["sentiment"]=="neutral" and x["emergency"]=="urgent"][:20]: print(f"[{o['category']}] {o['text'][:90]} | {o['features']}")
print("=== PA positive+attention ===")
for o in r.sample([x for x in rows if x["sentiment"]=="positive" and x["emergency"]=="attention"],10): print(f"[{o['category']}] {o['text'][:90]} | {o['features']}")
print("=== feature samples ===")
for feat in ["recovery","sarcasm","slang","hyperbole","mixed","implicit_risk","positive_feedback"]:
    print("--",feat)
    for o in r.sample([x for x in rows if feat in x["features"]],4): print("   ",o["text"][:85])

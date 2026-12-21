import json,glob,os
from collections import Counter
h=r"D:\毕设\代码\ml\data\类校园语料13400\_expand3000"
m=json.load(open(os.path.join(h,"manifest.json"),encoding="utf-8"))
CM={"NN":("negative","normal"),"NA":("negative","attention"),"NU":("negative","urgent"),"ZN":("neutral","normal"),"ZA":("neutral","attention"),"ZU":("neutral","urgent"),"PN":("positive","normal"),"PA":("positive","attention")}
for s in m["shards"]:
    fs=sorted(glob.glob(os.path.join(h,s["id"]+".part*.jsonl")))
    if not fs: print(s["id"],"MISSING"); continue
    rows=[json.loads(l) for f in fs for l in open(f,encoding="utf-8-sig") if l.strip()]
    cc=Counter((r.get("sentiment"),r.get("emergency")) for r in rows); fc=Counter(x for r in rows for x in (r.get("features") or []))
    cok=all(cc[CM[cb]]==v for cb,v in s["combos"].items()) and len(rows)==s["count"]; fok=all(fc[f]==v for f,v in s["features"].items())
    print(s["id"], "combos_ok" if cok else "COMBOS_BAD", "features_ok" if fok else "FEATURES_BAD", len(rows))

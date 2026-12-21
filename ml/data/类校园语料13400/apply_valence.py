# -*- coding: utf-8 -*-
"""把 valence 写入 类校园语料10000 / 扩充3000 / 13400 / 独立测试集800（原位新增字段）。"""
import os, json, glob

HERE = os.path.dirname(os.path.abspath(__file__))
V = os.path.join(HERE, "_valence")
FILES = [
    os.path.join(HERE, "类校园语料13400.jsonl"),
    os.path.join(HERE, "类校园语料扩充3000.jsonl"),
    os.path.join(HERE, "独立测试集800.jsonl"),
    os.path.join(HERE, "..", "类校园语料10000", "类校园语料10000.jsonl"),
]

def main():
    vals = {}
    for i in range(1, 21):
        for l in open(os.path.join(V, f"out_{i:02d}.jsonl"), encoding="utf-8"):
            if l.strip():
                o = json.loads(l); vals[o["id"]] = float(o["valence"])
    print("valence map", len(vals))
    for fn in FILES:
        rows = [json.loads(l) for l in open(fn, encoding="utf-8") if l.strip()]
        miss = [r["id"] for r in rows if r["id"] not in vals]
        assert not miss, (fn, miss[:5])
        out = []
        for r in rows:
            # put valence right after emergency for readability
            nr = {}
            for k in ("id", "text", "category", "sentiment", "emergency"):
                nr[k] = r[k]
            nr["valence"] = vals[r["id"]]
            for k in r:
                if k not in nr: nr[k] = r[k]
            out.append(nr)
        with open(fn, "w", encoding="utf-8") as f:
            for r in out: f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print("updated", os.path.basename(fn), len(out))

if __name__ == "__main__":
    main()

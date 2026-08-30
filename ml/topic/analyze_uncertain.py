"""uncertain 分桶分析：Fusion v2 uncertain 样本按 A/B/C/D 四类分桶。
A=Semantic低分(<0.40) B=Semantic gap小(<0.03) C=Semantic/LDA冲突 D=规则冲突
"""
import os, sys, io, json
from collections import Counter
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, os.path.dirname(__file__))
from fusion_classifier import fusion

BASE = os.path.join(os.path.dirname(__file__), "..")
VAL = os.path.join(BASE, "data", "models", "semantic", "semantic_val.jsonl")
SEM_LOW = 0.40
SEM_GAP = 0.03


def main():
    rows = [json.loads(l) for l in open(VAL, encoding='utf-8') if l.strip()]
    all_res = []
    for r in rows:
        res = fusion(r["text"])
        res["_text"] = r["text"]
        res["_true"] = r["label"]
        res["_diff"] = r.get("difficulty", "normal")
        all_res.append(res)

    uncertain = [x for x in all_res if x["uncertain"]]
    print(f"总样本={len(all_res)} uncertain={len(uncertain)} ({len(uncertain)/len(all_res)*100:.1f}%)")

    buckets = {"A": [], "B": [], "C": [], "D": []}
    for x in uncertain:
        sem_score = x["semantic_score"]
        sem_gap = x["top1_top2_gap"]
        sem_cat = x["semantic_category"]
        lda_cat = x["lda_category"]
        rule_cat = x["rule_category"]
        lda_valid = lda_cat is not None and x["lda_mapping_confidence"] != "low" and x["lda_score"] >= 0.45
        rule_conflict = rule_cat and rule_cat != sem_cat
        if sem_score < SEM_LOW:
            buckets["A"].append(x)
        elif sem_gap < SEM_GAP:
            buckets["B"].append(x)
        elif sem_cat != lda_cat and (lda_valid or x["lda_score"] > 0):
            buckets["C"].append(x)
        elif rule_conflict:
            buckets["D"].append(x)
        else:
            buckets["A"].append(x)

    for name in ["A", "B", "C", "D"]:
        items = buckets[name]
        if not items:
            print(f"\n===== {name}: 0 条 =====")
            continue
        acc = sum(1 for x in items if x["final_category"] == x["_true"]) / len(items)
        print(f"\n===== {name}: {len(items)} 条 ({len(items)/len(uncertain)*100:.1f}% of uncertain) =====")
        print(f"  准确率={acc:.3f}")
        conf = Counter((x["_true"], x["final_category"]) for x in items if x["_true"] != x["final_category"])
        top = conf.most_common(5)
        if top:
            print("  混淆对:")
            for (t, p), c in top:
                print(f"    真={t} 判={p} ({c})")

    print("\n===== 25条典型 uncertain（含文本） =====")
    shown = 0
    for name in ["B", "C", "A", "D"]:
        for x in buckets[name]:
            if shown >= 25:
                break
            print(f"[{name}] 真={x['_true']} 判={x['final_category']} sem={x['semantic_category']}({x['semantic_score']}) lda={x['lda_category']}({x['lda_score']}) rule={x['rule_category']} | {x['_text'][:26]}")
            shown += 1


if __name__ == "__main__":
    main()

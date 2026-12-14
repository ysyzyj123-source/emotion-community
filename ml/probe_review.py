"""Replay short inputs against V3 + keyword floor + teacher queue, no external calls."""
from collections import Counter
import json
import sys
from frozen_gpu import Encoder, DATA, ROOT
from prepare_upgrade import key, load
from probe_risk import scores
from sentiment.risk_policy import keyword_hit
sys.path.insert(0,str(ROOT.parent/"backend/app/services"))
from review import reason


def evaluate(gpu,rows):
    counts = {label:Counter() for label in ("normal","attention","urgent")}
    misses = Counter()
    for row,vec in zip(rows,gpu.encode([r["text"] for r in rows])):
        text = row["text"]
        prob = scores(gpu.heads,"emergency",vec)
        level = "紧急" if prob[2]>=.5 else "关注" if prob[1]>=.4 or keyword_hit(text) else "正常"
        decision = reason(text,dict(emergency=level, emergency_probs=dict(zip(("正常","关注","紧急"),prob))))
        tally = counts[row["emergency"]]
        tally["n"]+=1
        tally["before"]+=int(level!="正常")
        tally["extra"]+=int(bool(decision))
        tally["after"]+=int(level!="正常" or bool(decision))
        if level=="正常" and not decision and row["emergency"]!="normal":
            misses[row["scene"]]+=1
    return {"queue":counts,"missed":misses}


def main():
    gpu = Encoder()
    gpu.verify()
    gpu.use_sentiment()
    challenge=[]
    seen={key(r) for name in ("train","val","gold") for r in load("upgrade/sentiment_"+name)}
    for line in (DATA/"sentiment/review_challenge.tsv").read_text(encoding="utf8").splitlines():
        label,scene,text=line.split("|")
        row=dict(text=text,scene=scene,emergency=label)
        if key(row) in seen:
            raise ValueError("duplicate challenge input")
        seen.add(key(row))
        challenge.append(row)
    results={"gold":evaluate(gpu,load("upgrade/sentiment_gold")),
             "challenge":evaluate(gpu,challenge)}
    gpu.close()
    print(results)
    (DATA/"upgrade/review_gpu.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf8")


if __name__=="__main__":
    main()

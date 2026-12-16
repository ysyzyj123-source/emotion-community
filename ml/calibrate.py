"""Offline selection on validation only, fixed evaluation on held-out data."""
import json
from itertools import product
from frozen_gpu import Encoder, DATA
from prepare_upgrade import load, key
from probe_risk import summary, scores
from probe_candidate import label
from reply.augmentation import LABELS


def classify(rows, policy, risk):
    a,b = policy
    if risk:
        return [2 if z>=b else 1 if y>=a else 0 for x,y,z in rows]
    return [max(range(3),key=(x,y+a,z+b).__getitem__) for x,y,z in rows]


def choose(dev, test, risk):
    labels = ["normal","attention","urgent"] if risk else LABELS
    baseline = (.4,.5) if risk else (0,0)
    grid = product((.15,.2,.25,.3,.35,.4,.45),(.15,.2,.25,.3,.4,.5)) if risk else product(
        (-.5,-.2,-.1,0,.1,.2,.5),repeat=2)
    def evaluate(split,policy):
        y,rows=split
        return summary(y,classify(rows,policy,risk),labels)
    def quality(result):
        return result["macro_f1"],result["metrics"][labels[2]]["recall"]
    original=quality(evaluate(dev,baseline))
    best=baseline
    best_score=original
    for policy in grid:
        score=quality(evaluate(dev,policy))
        if score[0]>=original[0] and score[1]>=original[1] and score>best_score:
            best,best_score=policy,score
    before,after=evaluate(test,baseline),evaluate(test,best)
    return dict(policy=best,dev_before=original,dev_after=best_score,
                before=before,after=after)


def main():
    folder=DATA/"upgrade"
    head=json.loads((folder/"frozen_head.json").read_text(encoding="utf8"))
    gpu=Encoder()
    try:
        gpu.verify()
        def reply(name):
            rows=load("upgrade/reply_"+name)
            texts=[(r["context"]+"。 " if head["context"] and r["context"] else "")+r["text"] for r in rows]
            logits=[[sum(a*b for a,b in zip(w,v)) for w in head["head"]] for v in gpu.encode(texts)]
            return [LABELS.index(r["label"]) for r in rows],logits
        reply_result=choose(reply("val"),reply("test"),False)
        gpu.use_sentiment()
        val,gold=[load("upgrade/sentiment_"+s) for s in ("val","gold")]
        if set(map(key,val)) & set(map(key,gold)):
            raise ValueError("overlapping evaluation sets")
        def risk(rows):
            return ([label(r,"emergency") for r in rows],
                    [scores(gpu.heads,"emergency",v) for v in gpu.encode([r["text"] for r in rows])])
        results=dict(reply=reply_result,risk=choose(risk(val),risk(gold),True))
        (folder/"calibration.json").write_text(json.dumps(results,indent=2,ensure_ascii=False),encoding="utf8")
        for name,item in results.items():
            print(name,item["policy"],[(item[k]["macro_f1"],item[k]["matrix"]) for k in ("before","after")])
    finally:
        gpu.close()


if __name__=="__main__":
    main()

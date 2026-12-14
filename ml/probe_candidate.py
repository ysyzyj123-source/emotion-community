"""Two independent frozen-encoder heads; select by validation only. Offline only."""
from collections import Counter
import json
from frozen_gpu import Encoder, DATA
from prepare_upgrade import load
from probe_risk import summary


def classify(weights, v):
    return max(range(3), key=lambda i: sum(a*b for a,b in zip(weights[i],v)))


def label(row,kind):
    raw = row.get(kind,row.get("label"))
    if isinstance(raw,int):
        if raw not in range(3):
            raise ValueError(raw)
        return raw
    names = (["正常","关注","紧急","normal","attention","urgent"] if kind=="emergency"
             else ["负向","正向","中性","negative","positive","neutral"])
    return names.index(raw)%3


def main():
    gpu = Encoder()
    gpu.verify()
    train,dev,gold = [load("upgrade/sentiment_"+s) for s in ("train","val","gold")]
    vectors = gpu.encode([r["text"] for r in train+dev+gold])
    xdev = vectors[len(train):len(train)+len(dev)]
    xtest = vectors[-len(gold):]
    results, heads = {}, {}
    for kind,labels in (("sentiment",["negative","positive","neutral"]),
                        ("emergency",["normal","attention","urgent"])):
        ids = [i for i,r in enumerate(train) if kind!="emergency" or r.get("emergency_loss_mask",1)]
        ytrain = [label(train[i],kind) for i in ids]
        ydev = [label(r,kind) for r in dev]
        freq = Counter(ytrain)
        candidates = []
        for power in (0.,.5,1.):
            weights = [(len(ids)/(3*freq[t]))**power for t in ytrain]
            avg = sum(weights)/len(weights)
            head = gpu.train_head([vectors[i] for i in ids],ytrain,[w/avg for w in weights])
            report = summary(ydev,[classify(head,x) for x in xdev],labels)
            candidates.append((head,dict(balance=power,dev=report)))
        head, choice = max(candidates,key=lambda r:r[1]["dev"]["macro_f1"])
        heads[kind] = dict(labels=labels,head=head)
        test = summary([label(r,kind) for r in gold],[classify(head,x) for x in xtest],labels)
        results[kind] = dict(training_count=len(ids),candidates=[c for _,c in candidates],
                             selected=choice["balance"],gold=test)
        print(kind,len(ids),choice["balance"],choice["dev"]["macro_f1"],test["macro_f1"],test["matrix"])
    for name,data in (("candidate_heads",heads),("candidate_report",results)):
        (DATA/"upgrade"/(name+".json")).write_text(json.dumps(data,indent=2),encoding="utf8")
    gpu.close()


if __name__=="__main__":
    main()

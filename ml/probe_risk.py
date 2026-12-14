"""V3 network only: no API preprocessing, intervention rules, or external requests."""
import math
import json
from collections import Counter
from frozen_gpu import Encoder, DATA
from prepare_upgrade import load


def scores(heads,name,x):
    w = heads[name+"_head.weight"]
    bias = heads[name+"_head.bias"]
    logits = [b+sum(a*t for a,t in zip(x,w[i*768:(i+1)*768])) for i,b in enumerate(bias)]
    exp = [math.exp(v-max(logits)) for v in logits]
    return [p/sum(exp) for p in exp]


def summary(truth,pred,labels):
    matrix = [[sum(y==i and p==j for y,p in zip(truth,pred)) for j in range(3)] for i in range(3)]
    metrics = {}
    for i,name in enumerate(labels):
        n = sum(matrix[i])
        out = sum(r[i] for r in matrix)
        hit = matrix[i][i]
        metrics[name] = dict(n=n, recall=hit/max(n,1), precision=hit/max(out,1), f1=2*hit/max(n+out,1))
    return dict(matrix=matrix,labels=labels,metrics=metrics,
                macro_f1=sum(r["f1"] for r in metrics.values())/3,
                accuracy=sum(matrix[i][i] for i in range(3))/len(truth))


def main():
    gpu = Encoder()
    gpu.verify()
    gpu.use_sentiment()
    rows = load("upgrade/sentiment_gold")
    vecs = gpu.encode([r["text"] for r in rows])
    labels = ["normal","attention","urgent"]
    sentiments = ["negative","positive","neutral"]
    y = [labels.index(r["emergency"]) for r in rows]
    actual = [sentiments.index(r["sentiment"]) for r in rows]
    risk = [scores(gpu.heads,"emergency",v) for v in vecs]
    sent = [scores(gpu.heads,"sentiment",v) for v in vecs]
    pred = [2 if p[2]>=.5 else 1 if p[1]>=.4 else 0 for p in risk]
    mood = [p.index(max(p)) if max(p)>=.6 else 2 for p in sent]
    report = dict(sentiment=summary(actual,mood,sentiments),risk=summary(y,pred,labels),
                  missed_review=Counter(r["scene"] for r,t,p in zip(rows,y,pred) if t>0 and p==0),
                  urgent_brier=sum((p[2]-int(t==2))**2 for p,t in zip(risk,y))/len(rows))
    print(report)
    (DATA/"upgrade/risk_gpu.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    gpu.close()


if __name__=="__main__":
    main()

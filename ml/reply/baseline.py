"""Leakage-resistant sanity check on the new reply split, no Torch dependencies."""
import math
from collections import Counter
from statistics import mean


def features(row, context):
    counts = Counter()
    for field in (("text", "context") if context else ("text",)):
        s = row.get(field, "")
        for n in (1, 2):
            counts.update((field, s[i:i+n]) for i in range(len(s)-n+1))
    return counts


def predict(train, test, context):
    docs = [features(r,context) for r in train]
    df = Counter(k for doc in docs for k in doc)
    def vector(doc):
        v = {k: (1+math.log(n))*(1+math.log((1+len(train))/(1+df[k])))
             for k,n in doc.items() if k in df}
        norm = math.sqrt(sum(x*x for x in v.values())) or 1
        return {k:x/norm for k,x in v.items()}
    vectors = [vector(d) for d in docs]
    labels = sorted({r["label"] for r in train})
    predictions = []
    for row in test:
        q = vector(features(row,context))
        sim = [sum(x*v.get(k,0) for k,x in q.items()) for v in vectors]
        votes = Counter()
        for i in sorted(range(len(sim)), key=sim.__getitem__, reverse=True)[:5]:
            votes[train[i]["label"]] += sim[i]
        ranked = sorted(labels,key=votes.__getitem__,reverse=True)
        margin = (votes[ranked[0]] - votes[ranked[1]]) / max(sum(votes.values()), 1e-9)
        predictions.append((ranked[0], margin))
    return predictions


def metrics(test, predictions, context):
    labels = sorted({r["label"] for r in test})
    pairs = [(r["label"],p[0]) for r,p in zip(test,predictions)]
    def f1(label):
        return 2*sum(a==b==label for a,b in pairs)/max(1,sum((a==label)+(b==label) for a,b in pairs))
    return {
        "context":context, "n":len(pairs),
        "accuracy":round(mean(a==b for a,b in pairs),4),
        "macro_f1":round(mean(map(f1,labels)),4),
        "f1":{label:round(f1(label),4) for label in labels},
        "by_source":{src:round(mean(a==b for (a,b),r in zip(pairs,test) if r["source"]==src),4)
                     for src in sorted({r["source"] for r in test})},
    }


def compare(train, dev, test):
    """Select the routing threshold on validation only. Prefer fewer context calls on ties."""
    def route(a,b,threshold):
        return [y if x[1] < threshold else x for x,y in zip(a,b)]
    base, paired = (predict(train,dev,c) for c in (False,True))
    grid = (0.,.1,.2,.3,.4,.5,.6,.7,.8,.9,1.01)
    def score(t):
        return metrics(dev,route(base,paired,t),"gated")["macro_f1"]
    best = max(grid,key=score)
    a,b = (predict(train,test,c) for c in (False,True))
    gated = metrics(test,route(a,b,best),"gated")
    gated.update(threshold=best, dev_macro_f1=score(best),
                 routed=sum(m < best for _,m in a))
    return [metrics(test,a,False),metrics(test,b,True),gated]

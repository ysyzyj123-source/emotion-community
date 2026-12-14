"""Offline GPU classification experiment. Does not load or replace ReplyBERT."""
import json
from frozen_gpu import Encoder, DATA
from prepare_upgrade import check_reply, load
from reply.augmentation import LABELS, training_weights
from reply.baseline import metrics


def predict(head, vec):
    return LABELS[max(range(3), key=lambda j: sum(a*b for a,b in zip(head[j],vec)))]


def main():
    gpu = Encoder()
    reference = gpu.verify()
    train,dev,test = [load("upgrade/reply_"+p) for p in ("augmented","val","test")]
    check_reply([train,dev,test])
    rows = train+dev+test
    candidates = []
    for context in (False,True):
        texts = [(r["context"]+"。 " if context and r["context"] else "")+r["text"] for r in rows]
        vectors = gpu.encode(texts)
        print("encoded",len(vectors),"context",context,flush=True)
        for augmented in (False,True):
            subset = [i for i,r in enumerate(train) if augmented or r["source"]!="weak_composed"]
            head = gpu.train_head([vectors[i] for i in subset],
                                  [LABELS.index(train[i]["label"]) for i in subset],
                                  training_weights([train[i] for i in subset]))
            preds = [(predict(head,v),0) for v in vectors[len(train):]]
            report = dict(augmented=augmented, context=context,
                          dev=metrics(dev,preds[:len(dev)],context))
            candidates.append((report,head,preds[len(dev):]))
    best,head,preds = max(candidates,key=lambda c:c[0]["dev"]["macro_f1"])
    report = dict(reference_cosine=reference, candidates=[r for r,_,_ in candidates],
                  selected=best, test=metrics(test,preds,best["context"]))
    folder = DATA/"upgrade"
    (folder/"frozen_head.json").write_text(json.dumps(dict(labels=LABELS,head=head,context=best["context"],
        encoder="shibing624/text2vec-base-chinese",max_length=128),ensure_ascii=False),encoding="utf8")
    (folder/"frozen_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    print("selected",best,"test",report["test"])
    gpu.close()


if __name__=="__main__":
    main()

"""One final holdout comparison after recipe selection. Never trains or chooses weights."""
import json
import sys
import numpy as np
from scipy.special import softmax
from sklearn.metrics import confusion_matrix
from ensemble import Predictor, measure, digest, RECIPE
from classical import baseline
from train import OUT, C, H, LABELS, targets, read, ML

sys.path.insert(0,str(ML/'topic'))
from business_rules import detect_business


def evaluate():
    out = OUT/'final.json'
    if out.exists():
        raise RuntimeError('Existing evaluation preserved.')
    predictor = Predictor()
    groups = [read(H/'topic_gold_test.jsonl'),read(C/'独立测试集800.jsonl')]
    assert list(map(len,groups))==[300,800]
    texts = [r['text'] for group in groups for r in group]
    prob = predictor.probabilities(texts)
    old = softmax(baseline(texts),axis=1)
    report = {'recipe_sha256':digest(RECIPE)}
    for title,group,slice_ in zip(['gold','campus_test'], groups,[slice(None,300),slice(300,None)]):
        y = targets(group)
        metrics = {}
        for k,probs in [('original',old[slice_]), ('v4',prob[slice_])]:
            assert np.allclose(probs.sum(1),1,atol=1e-5)
            result = measure(y,probs)
            pred = probs.argmax(1)
            cm = confusion_matrix(y,pred,labels=range(12))
            result['confusion_matrix'] = cm.tolist()
            result['recall'] = dict(zip(LABELS,(cm.diagonal()/cm.sum(1)).tolist()))
            # Local strong rules are the only offline overrides of argmax.
            routed = pred.copy()
            for i,r in enumerate(group):
                d = detect_business(r['text'])
                if d.get('category') and d['score']>=.6:
                    routed[i]=LABELS.index(d['category'])
            rr=measure(y,np.eye(12)[routed])
            result['with_strong_rules'] = {k:rr[k] for k in ('correct','acc','macro_f1')}
            metrics[k]=result
            print(title,k,result['correct'],result['acc'],result['macro_f1'],result['top3'],result['with_strong_rules'],flush=True)
        old_ok = old[slice_].argmax(1)==y
        new_ok = prob[slice_].argmax(1)==y
        metrics['fixed'] = int((~old_ok & new_ok).sum())
        metrics['regressed'] = int((old_ok & ~new_ok).sum())
        report[title]=metrics
    with out.open('x',encoding='utf8') as f:
        json.dump(report,f,ensure_ascii=False,indent=2)


if __name__=='__main__':
    evaluate()

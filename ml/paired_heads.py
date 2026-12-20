"""Offline frozen BERT experiments. No writes to deployed checkpoints."""
import os, sys, json, hashlib, time, re, unicodedata
from pathlib import Path
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false")
import torch
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, f1_score
from transformers import AutoTokenizer
from sentiment.model import MultiTaskBert
from reply.model import ReplyBert

ROOT = Path(__file__).resolve().parent / 'data'
DATA = ROOT / 'upgrade'
OUT = DATA / 'paired_heads_v2'
DEVICE = 'cuda' if torch.cuda.is_available() else 'cpu'
torch.set_num_threads(3)


def key(r):
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFKC', r['text']).lower()) or r['text']


def score(y, p):
    m = confusion_matrix(y, p, labels=[0,1,2])
    return dict(n=len(y), correct=int(m.trace()), accuracy=float(m.trace()/len(y)),
                macro_f1=float(f1_score(y,p,labels=[0,1,2],average='macro')), matrix=m.tolist())


def passes(old, new, critical):
    return (new['correct'] >= old['correct'] and new['macro_f1'] >= old['macro_f1']
            and new['matrix'][critical][critical] >= old['matrix'][critical][critical])


def run(risk):
    name = 'risk' if risk else 'reply'
    files = ['sentiment_train','sentiment_val','sentiment_gold'] if risk else ['reply_augmented','reply_val','reply_test']
    labels = ['正常','关注','紧急'] if risk else ['中性','友善','攻击']
    def target(r):
        v = r['emergency'] if risk else r['label']
        if isinstance(v,int):
            return v
        return labels.index(dict(normal='正常',attention='关注',urgent='紧急').get(v,v))
    sets = [[r for r in map(json.loads,(DATA/(f+'.jsonl')).read_text(encoding='utf8').splitlines())
             if r.get('emergency_loss_mask',1)] for f in files]
    probe = json.loads(Path(__file__).with_name('paired_probe.json').read_text(encoding='utf8'))[name]
    sets.append([dict(text=t,context=c,label=labels[i],emergency=i) for i,c,t in probe])
    if risk:
        sets[1].extend(map(json.loads,(ROOT/'sentiment/risk/boundary_val.jsonl').read_text(encoding='utf8').splitlines()))
        sets.append([dict(text=t,emergency=v) for v,t in (line.split('\t',1) for line in
                     (ROOT/'sentiment/gold/campus_risk_boundary_holdout.tsv').read_text(encoding='utf8').splitlines() if line.strip())])
    seen = set(map(key,sets[4])) if risk else set()
    for j in (2,1,0):
        if j != 2:
            sets[j] = [r for r in sets[j] if key(r) not in seen]
        seen.update(map(key,sets[j]))
    assert not seen.intersection(map(key,sets[3]))
    y = [np.array(list(map(target,s))) for s in sets]
    folder = ROOT/'models'/('multitask_bert_v3_multidomain' if risk else 'reply_bert')
    digest = hashlib.sha256((folder/'model.safetensors').read_bytes()).hexdigest()
    tok = AutoTokenizer.from_pretrained(str(folder),local_files_only=True)
    model = (MultiTaskBert if risk else ReplyBert).from_pretrained(str(folder),local_files_only=True).eval().to(DEVICE)
    start = time.perf_counter()
    base, features, probs = [], [], []
    @torch.inference_mode()
    def encode(rows, pair):
        vectors, predictions = [], []
        for i in range(0,len(rows),32):
            batch = rows[i:i+32]
            args = [[r['text'].strip() for r in batch]]
            if pair:
                args.insert(0,[(r.get('context') or '')[:512] for r in batch])
            x = tok(*args,truncation=True,padding=True,max_length=128,return_tensors='pt').to(DEVICE)
            h = model.bert(**x)[1]
            vectors.append(h.cpu().numpy())
            if risk:
                p = model.emergency_head(h).softmax(-1)
                probs.extend(p.cpu().tolist())
                pred = torch.where(p[:,2]>=.5,2,(p[:,1]>=.4).long())
            else:
                a = model.aggression_head(h).sigmoid().flatten()
                s = model.sunshine_head(h).sigmoid().flatten()
                pred = torch.where(a>=.65,2,(s>=.7).long())
            predictions.extend(pred.tolist())
        return np.concatenate(vectors), np.array(predictions)
    for rows in sets:
        h,p = encode(rows,False)
        features.append(h)
        base.append(p)
    variants = {'single':features}
    if not risk:
        variants['pair'] = [np.concatenate([h,encode(rows,True)[0]],axis=1) for h,rows in zip(features,sets)]
    candidates = []
    for mode, xs in variants.items():
        for weight in (None,'balanced'):
            for c in (.001,.01,.1,1):
                clf = LogisticRegression(C=c,class_weight=weight,max_iter=500).fit(xs[0],y[0])
                logits = clf.decision_function(xs[1])
                for offset in (0,.25,.5,1,1.5,2,2.5,3,4,5):
                    pred = (logits+[0,0,offset]).argmax(1)
                    val = score(y[1],pred)
                    if passes(score(y[1],base[1]),val,2):
                        candidates.append((val['macro_f1'],val['correct'],mode,c,weight,clf,offset))
    if risk:
        # Choose escalation thresholds on development data only.
        ps = np.split(np.array(probs),np.cumsum(list(map(len,sets)))[:-1])
        def classify(p,a,u):
            return np.where(p[:,2]>=u,2,(p[:,1]>=a).astype(int))
        options = []
        for a in (.4,.3,.2,.1,.05,.025,.01,.005,.001):
            for u in (.5,.4,.3,.2,.1,.05,.025):
                val = score(y[1],classify(ps[1],a,u))
                if passes(score(y[1],base[1]),val,2):
                    options.append((val['macro_f1'],val['correct'],a,u))
        _,_,a,u = max(options)
        mode,c,weight,offset = 'thresholds',None,None,None
        predictions = [classify(p,a,u) for p in ps]
    else:
        _,_,mode,c,weight,clf,offset = max(candidates,key=lambda v:v[:2])
        clf.intercept_[2] += offset
        predictions = [clf.predict(x) for x in variants[mode]]
    report = dict(checkpoint_sha256=digest, labels=labels, train=len(y[0]),mode=mode,C=c,weight=weight,
                  device=DEVICE,seconds=round(time.perf_counter()-start,2))
    report['calibration'] = [a,u] if risk else offset
    for j,split in enumerate(['train','validation','test','probe','boundary'][:len(sets)]):
        if j:
            report[split] = dict(old=score(y[j],base[j]),new=score(y[j],predictions[j]))
    report['eligible'] = all(passes(**report[s],critical=2) for s in ('validation','test','probe')) and report['test']['new']['correct']>report['test']['old']['correct']
    if risk:
        report['eligible'] &= passes(**report['boundary'],critical=2)
    print(name,json.dumps(report,ensure_ascii=False),flush=True)
    (OUT/(name+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    if not risk:
        np.savez(OUT/(name+'.npz'),coef=clf.coef_,bias=clf.intercept_)


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    for flag in (False,True):
        run(flag)
        torch.cuda.empty_cache()

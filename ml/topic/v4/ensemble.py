"""Validation selection and batch inference for the independent V4 topic model."""
import json
import itertools
import hashlib
import joblib
import numpy as np
from scipy.special import softmax, log_softmax
from scipy.optimize import minimize_scalar
from safetensors.torch import load_file
from train import OUT, BASE, LABELS, Topic, tokenize, predict, data, targets, SOURCES

EXPERTS = ['base_42', 'large_73', 'base_2026', 'base_123', 'lr', 'lexical']
RECIPE = OUT/'selected.json'


def digest(f):
    with f.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def assets(names):
    for name in names:
        if name == 'lr':
            yield BASE/'topic.joblib'
            yield from (p for p in (BASE/'encoder').rglob('*') if p.is_file())
        elif name == 'lexical':
            yield OUT/'lexical.joblib'
        else:
            folder = OUT/name
            yield folder/'info.json'
            yield folder/'model.safetensors'
            src = SOURCES[json.loads((folder/'info.json').read_bytes())['kind']]
            yield src/'config.json'
            yield src/'vocab.txt'


def fingerprints(names):
    return {p.relative_to(OUT.parent).as_posix():digest(p) for p in sorted(set(assets(names)))}


def measure(y,p):
    m = np.bincount(y*12+p.argmax(1),minlength=144).reshape(12,12)
    diag = np.diag(m)
    return dict(n=int(len(y)), correct=int(diag.sum()), acc=float(diag.sum()/len(y)),
                macro_f1=float(np.mean(2*diag/np.maximum(1,m.sum(0)+m.sum(1)))),
                top3=float(np.mean((p.argsort(1)[:,-3:]==y[:,None]).any(1))))


def compare(y,p,n):
    return [measure(y[:n],p[:n]), measure(y[n:],p[n:])]


def objective(metrics):
    return sum(x['macro_f1'] for x in metrics)/2


def combine(prob,weights,mode):
    names = list(weights)
    stack = np.stack([prob[k] for k in names])
    w = np.array([weights[k] for k in names], dtype=float)[:,None,None]
    if mode == 'gate':
        # Per-post confidence margin modulates each expert's validation weight.
        s = np.sort(stack,axis=2)
        w = w*(.5 + (s[:,:,-1]-s[:,:,-2])[:,:,None])
    if mode == 'log':
        return softmax((w*np.log(stack.clip(1e-12))).sum(0)/w.sum(0),axis=1)
    avg = (stack*w).sum(0)/w.sum(0)
    if mode == 'top3':
        # Re-rank only the three most likely classes by geometric consensus.
        idx = avg.argsort(1)[:,-3:]
        votes = np.take_along_axis(stack,idx[None,:,:],axis=2)
        rank = softmax((w*np.log(votes.clip(1e-12))).sum(0)/w.sum(0),axis=1)
        mass = np.take_along_axis(avg,idx,axis=1).sum(1,keepdims=True)
        np.put_along_axis(avg,idx,rank*mass,axis=1)
    return avg


def select():
    _,_,dev,val = data()
    y = targets(dev+val)
    n = len(dev)
    probs, temps, single, best = {}, {}, {}, {}
    for name in EXPERTS:
        path = OUT/(name+'.npy') if name in ('lr','lexical') else OUT/name/'dev.npy'
        z = np.load(path).astype(float)
        assert z.shape == (len(y),12) and np.isfinite(z).all()
        def loss(t):
            a = -log_softmax(z/t,axis=1)[np.arange(len(y)),y]
            return (a[:n].mean()+a[n:].mean())/2
        temps[name] = float(minimize_scalar(loss,bounds=(.3,4),method='bounded').x)
        probs[name] = softmax(z/temps[name],axis=1)
        single[name] = compare(y,probs[name],n)
        print(name,single[name],flush=True)
    # Coarse quarter-weight grid; deterministic tie break in favour of smaller ensembles.
    for keys in itertools.combinations_with_replacement(EXPERTS,4):
        weights = {k:keys.count(k)/4 for k in dict.fromkeys(keys)}
        for mode in (['mean'] if len(weights)==1 else ['mean','gate','log','top3']):
            p = combine(probs,weights,mode)
            scores = compare(y,p,n)
            if any(a['macro_f1'] < b['macro_f1']-1e-8 for a,b in zip(scores,single['lr'])):
                continue
            result = dict(weights=weights,mode=mode,dev=scores,score=objective(scores))
            if mode not in best or (result['score'],-len(weights)) > (best[mode]['score'],-len(best[mode]['weights'])):
                best[mode]=result
    chosen = max(best.values(),key=lambda r:(r['score'],-len(r['weights'])))
    print('chosen',chosen,flush=True)
    config = dict(**chosen,labels=LABELS,temperature={k:temps[k] for k in chosen['weights']},
                  sha256=fingerprints(chosen['weights']))
    with RECIPE.open('x',encoding='utf8') as f:
        json.dump(config,f,ensure_ascii=False,indent=2)
    (OUT/'validation.json').write_text(json.dumps(dict(single=single,best=best),indent=2),'utf8')


class Predictor:
    def __init__(self):
        self.config = json.loads(RECIPE.read_bytes())
        self.weights = self.config['weights']
        if self.config['labels'] != LABELS or self.config['sha256'] != fingerprints(self.weights):
            raise ValueError('V4 model files or label order changed')
        self.models = {}
        for name in self.weights:
            if name=='lexical':
                self.models[name]=joblib.load(OUT/'lexical.joblib')
            elif name=='lr':
                from sentence_transformers import SentenceTransformer
                self.models[name]=(SentenceTransformer(str(BASE/'encoder'),local_files_only=True),
                                   joblib.load(BASE/'topic.joblib'))
            else:
                info = json.loads((OUT/name/'info.json').read_bytes())
                kind = info['kind']
                model = Topic(kind,init=False,multi=info.get('multi',False))
                model.load_state_dict(load_file(str(OUT/name/'model.safetensors')))
                self.models[name]=(kind,model.eval().cuda())

    def probabilities(self,texts):
        prob = {}
        for name,model in self.models.items():
            if name=='lr':
                enc,clf=model
                z = clf.decision_function(enc.encode(texts,normalize_embeddings=True,show_progress_bar=False))
            elif name=='lexical':
                z = model.decision_function(texts)
            else:
                kind,net=model
                z = predict(net,tokenize(kind,texts),list(range(len(texts))))
            prob[name]=softmax(z.astype(float)/self.config['temperature'][name],axis=1)
        return combine(prob,self.weights,self.config['mode'])


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['--select']:
        select()
    elif len(sys.argv)>1:
        for p in Predictor().probabilities(sys.argv[1:]):
            print(json.dumps({LABELS[i]:round(float(p[i]),5) for i in p.argsort()[::-1][:3]},ensure_ascii=False))
    else:
        raise SystemExit('Provide one or more texts, or --select after training')

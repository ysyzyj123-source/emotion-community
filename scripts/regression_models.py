"""Read-only regression for the four Empathia models; no production writes.

Reply uses the existing local predictor. Topic, sentiment and search are
strictly offline, with no external API calls or telemetry.
"""
import argparse
import json
import math
import os
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'backend'))
from app.services.taxonomy import route_topic, experimental_route_topic, EXPERIMENT_LABELS
import requests

OUT = ROOT/'ml/data/upgrade/mutual_support_regression'
OUT.mkdir(exist_ok=True)


def read(path):
    return [json.loads(line) for line in (ROOT/path).read_text(encoding='utf-8-sig').splitlines() if line.strip()]


def metrics(truth, pred):
    labels = sorted(set(truth))
    confusion = Counter(zip(truth, pred))
    per = {}
    for label in labels:
        tp = confusion[label, label]
        actual = truth.count(label)
        predicted = pred.count(label)
        per[label] = dict(n=actual, correct=tp, recall=tp/actual,
                          precision=tp/predicted if predicted else 0,
                          f1=2*tp/(actual+predicted) if actual+predicted else 0)
    return dict(n=len(truth), correct=sum(a==b for a,b in zip(truth,pred)),
                accuracy=sum(a==b for a,b in zip(truth,pred))/len(truth),
                macro_f1=sum(v['f1'] for v in per.values())/len(per), per_class=per)


def save(name, data):
    (OUT/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(name, json.dumps({k:v for k,v in data.items() if k!='predictions'},ensure_ascii=False),flush=True)


def predict(port, rows):
    s=requests.Session(); s.trust_env=False
    for i,row in enumerate(rows,1):
        r=s.post(f'http://127.0.0.1:{port}/predict',json={'text':row['text'],'context':row.get('context','')}, timeout=60)
        r.raise_for_status(); d=r.json()
        if not d.get('model_version'): raise RuntimeError(f'Invalid model response: port {port}')
        if i % 25 == 0: print(f'{port}: {i}/{len(rows)}',flush=True)
        yield d


def offline():
    # Do not contact model hubs, telemetry or remote text reviewers. The
    # loaded checkpoints and evaluation inputs stay on the local computer.
    os.environ.update(CUDA_VISIBLE_DEVICES='-1',HF_HUB_OFFLINE='1',
                      TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',
                      DO_NOT_TRACK='1',WANDB_DISABLED='true',TOKENIZERS_PARALLELISM='false')
    os.environ.pop('DEEPSEEK_API_KEY',None)
    def blocked(*args, **kwargs):
        raise RuntimeError('Offline regression: outbound connection disabled')
    import socket
    socket.socket.connect=blocked
    socket.socket.connect_ex=blocked
    requests.sessions.Session.request=blocked
    import torch
    torch.set_num_threads(3)
    torch.set_num_interop_threads(1)
    return torch


def reply():
    rows=read('ml/data/upgrade/reply_test.jsonl')
    result=list(predict(5053,rows)); truth=[r['label'] for r in rows]
    report=metrics(truth,[r['label'] for r in result])
    report['version']=sorted({r['model_version'] for r in result})
    for k in ('aggression','sunshine'):
        report[k+'_mae']=sum(abs(r[k]-d[k]) for r,d in zip(rows,result))/len(rows)
    report['baseline']=json.loads((ROOT/'ml/data/upgrade/reply_v1_service_baseline.json').read_text(encoding='utf-8'))
    save('reply',report)


def sentiment():
    torch=offline()
    sys.path.insert(0,str(ROOT/'ml/sentiment'))
    import server as model
    model.load_model()
    rows=read('ml/data/upgrade/sentiment_gold.jsonl'); result=[]
    # Same raw checkpoint decision thresholds as the historical GPU report.
    raw_s=[]; raw_r=[]
    with torch.inference_mode():
        for start in range(0,len(rows),16):
            tokens=model.tokenizer([r['text'] for r in rows[start:start+16]],truncation=True,padding=True,max_length=128,return_tensors='pt')
            pred=model.model(**tokens)
            for s,r in zip(pred['sentiment_logits'].softmax(-1).tolist(),pred['emergency_logits'].softmax(-1).tolist()):
                raw_s.append(('负向','正向','中性')[s.index(max(s)) if max(s)>=.6 else 2])
                raw_r.append(('正常','关注','紧急')[2 if r[2]>=.5 else 1 if r[1]>=.4 else 0])
    for i,row in enumerate(rows,1):
        result.append(model.infer(row['text'],allow_llm=False))
        if i%25==0: print(f'sentiment offline: {i}/{len(rows)}',flush=True)
    sm=dict(negative='负向',positive='正向',neutral='中性')
    rm=dict(normal='正常',attention='关注',urgent='紧急')
    from app.services.sentiment_fusion import sentiment_fusion
    from app.services.risk_recheck import apply_risk_recheck
    fused=[apply_risk_recheck(r['text'],sentiment_fusion(r['text'],d)) for r,d in zip(rows,result)]
    st=[sm[r['sentiment']] for r in rows]; rt=[rm[r['emergency']] for r in rows]
    save('sentiment',dict(mode='offline_no_remote_recheck',version=sorted({r['model_version'] for r in result}),
         raw_sentiment=metrics(st,raw_s),raw_risk=metrics(rt,raw_r),
         service_sentiment=metrics(st,[d['sentiment'] for d in result]),service_risk=metrics(rt,[d['emergency'] for d in result]),
         local_backend_sentiment=metrics(st,[d['final_sentiment'] for d in fused]),local_backend_risk=metrics(rt,[d['emergency'] for d in fused]),
         llm_rechecks=sum(bool(d.get('llm_recheck')) for d in result)))


def topic():
    offline()
    sys.path.insert(0,str(ROOT/'ml/topic'))
    import fusion_classifier as fc
    fc.DEEPSEEK_API_KEY=''
    fc.MODEL_NAME=str(next((ROOT/'ml/data/models/hf_cache/models--shibing624--text2vec-base-chinese/snapshots').iterdir()))
    rows=read('ml/sentiment/人工训练数据/topic_gold_test.jsonl')
    new_rows=read('ml/data/upgrade/mutual_support_topic_probe.jsonl')
    enc,_,meta=fc._load_semantic()
    embeds=enc.encode([r['text'] for r in rows+new_rows],normalize_embeddings=True,batch_size=16,show_progress_bar=False)
    probabilities=fc._clf.predict_proba(embeds)
    results=[fc._route(r['text'],dict(zip(meta['labels'],map(float,p)))) for r,p in zip(rows+new_rows,probabilities)]
    result=results[:len(rows)]; truth=[r['primary_category'] for r in rows]
    pred=[r['final_category'] for r in result]
    routed=[experimental_route_topic(r['text'],d) for r,d in zip(rows,pred)]
    production=[route_topic(r['text'],d) for r,d in zip(rows,pred)]
    save('topic_legacy',dict(raw=metrics(truth,pred),routed=metrics(truth,routed),production=metrics(truth,production),
        version='topic_fusion_v3_human_lr (offline; no DeepSeek)',
        changed=sum(p!=q for p,q in zip(pred,routed)),
        predictions=[dict(index=i,expected=t,raw=p,routed=q) for i,(t,p,q) in enumerate(zip(truth,pred,routed))]))
    new_raw=[d['final_category'] for d in results[len(rows):]]
    new_routed=[EXPERIMENT_LABELS[experimental_route_topic(r['text'],d)] for r,d in zip(new_rows,new_raw)]
    new_truth=[r['label'] for r in new_rows]
    save('topic_new',dict(raw_mapping=metrics(new_truth,[EXPERIMENT_LABELS[p] for p in new_raw]),routed=metrics(new_truth,new_routed),
         predictions=[dict(index=i,expected=t,raw=p,routed=q) for i,(t,p,q) in enumerate(zip(new_truth,new_raw,new_routed))]))


def search():
    # Use CPU and the same frozen model snapshot to preserve memory on the
    # production GPU. All corpus data is synthetic; never replace live index.
    offline()
    os.environ['TEXT2VEC_MODEL_PATH']=str(next((ROOT/'ml/data/models/hf_cache/models--shibing624--text2vec-base-chinese/snapshots').iterdir()))
    sys.path.insert(0,str(ROOT/'ml/search'))
    from search_engine import SearchEngine
    from eval_search_mixed import load,build_queries,p_at_k,recall_at_k,ndcg_at_k
    from ranking import rank_hits
    import numpy as np
    posts,sem=load(); queries=build_queries(posts,sem); engine=SearchEngine(); engine.build_from_docs(posts)
    qvec=np.asarray(engine._encode([q['text'] for q in queries]),dtype='float32')
    scores,indices=engine.index.search(qvec,50)
    now=max(d['created_ts'] for d in posts)
    all_metrics={m:[] for m in ('hybrid','vector','rrf')}
    for i,q in enumerate(queries):
        sh={int(j):float(s) for j,s in zip(indices[i],scores[i]) if j>=0}
        bs=engine.bm25.get_scores(engine._tokenize(q['text']))
        bh={int(j):float(bs[j]) for j in np.argsort(-bs)[:50] if bs[j]>0}
        for m in all_metrics:
            ranked=[x['post_id'] for x in rank_hits(posts,sh,bh,m,q['text'],10,engine._make_snippet,now)]
            all_metrics[m].append([p_at_k(ranked,q['rel'],5),recall_at_k(ranked,q['rel'],10),ndcg_at_k(ranked,q['rel'],5)])
    save('search',dict(posts=len(posts),queries=len(queries),metrics={m:dict(zip(('p5','recall10','ndcg5'),np.mean(v,axis=0).tolist())) for m,v in all_metrics.items()}))


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('section',choices=['reply','sentiment','topic','search']); args=p.parse_args(); globals()[args.section]()

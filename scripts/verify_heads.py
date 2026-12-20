"""Offline production-path A/B: no remote review, no database writes."""
import os, sys, json, time
from pathlib import Path
from regression_models import ROOT, read
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
os.environ.pop('DEEPSEEK_API_KEY',None)
import socket
def blocked(*a,**kw):
    raise RuntimeError('offline')
socket.socket.connect = socket.socket.connect_ex = blocked
import torch
torch.set_num_threads(3)
sys.path.insert(0,str(ROOT/'ml'))
from paired_heads import score, OUT
kind = sys.argv[1]
assert kind in ('risk','reply')
sys.path.insert(0,str(ROOT/'ml'/('sentiment' if kind=='risk' else 'reply')))
import server
server.load_model()
from model_metrics import register_metrics
register_metrics(server.app, lambda: server.MODEL_VERSION if kind=='risk' else server.version())
quantized = '--int8' in sys.argv
if quantized:
    server.device = torch.device('cpu')
    server.model = torch.ao.quantization.quantize_dynamic(server.model.cpu(),{torch.nn.Linear},dtype=torch.qint8)
    if kind=='reply':
        server.head = tuple(t.cpu() for t in server.head)
report = {}
if kind == 'risk':
    assert server.ATTENTION_THRESHOLD == .001
    from app.services.sentiment_fusion import sentiment_fusion
    from app.services.risk_recheck import apply_risk_recheck
    rows = read('ml/data/upgrade/sentiment_gold.jsonl')
    truth = [('normal','attention','urgent').index(r['emergency']) for r in rows]
    st = [('negative','positive','neutral').index(r['sentiment']) for r in rows]
    for version, threshold in [('old',.4),('new',.001)]:
        server.ATTENTION_THRESHOLD = threshold
        preds, sent = [], []
        start = time.perf_counter()
        for row in rows:
            t = row['text']
            r = apply_risk_recheck(t,sentiment_fusion(t,server.infer(t,allow_llm=False)))
            preds.append(server.EMG_LABELS.index(r['emergency']))
            sent.append(['负向','正向','中性'].index(r['final_sentiment']))
        report[version] = dict(risk=score(truth,preds),sentiment=score(st,sent),seconds=time.perf_counter()-start)
else:
    rows = read('ml/data/upgrade/reply_test.jsonl')
    labels = ['中性','友善','攻击']
    truth = [labels.index(r['label']) for r in rows]
    with server.app.test_client() as client:
        head = server.head
        assert head is not None
        for version in ('old','new'):
            server.head = None if version=='old' else head
            start = time.perf_counter()
            outputs = [client.post('/predict',json={'text':r['text'],'context':r.get('context','')}).get_json() for r in rows]
            report[version] = dict(reply=score(truth,[labels.index(d['label']) for d in outputs]),seconds=time.perf_counter()-start)
            values = [(d['aggression'],d['sunshine']) for d in outputs]
            if version=='old':
                original = values
            else:
                assert original == values
with server.app.test_client() as client:
    assert client.post('/predict',json={'text':'今天选课顺利'}).status_code==200
    metrics = client.get('/internal/metrics').get_json()
    assert metrics['samples']>0 and metrics['version']
    print(metrics)
print(report)
(OUT/(kind+('_int8' if quantized else '_service')+'.json')).write_text(json.dumps(report,indent=2),encoding='utf8')

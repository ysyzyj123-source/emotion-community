"""Local 12-way classifiers. No test-set scoring here."""
import json, random, time, unicodedata, re
from pathlib import Path
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from safetensors.torch import load_file, save_file
from sklearn.metrics import f1_score
from transformers import BertModel, BertConfig, BertTokenizer

ML = Path(__file__).resolve().parents[2]
DATA = ML/'data'
MODELS = DATA/'models'
BASE = MODELS/'frozen_campus_20261221'
OUT = MODELS/'topic_v4_1226'
H = ML/'sentiment/人工训练数据'
C = DATA/'类校园语料13400'
LABELS = json.loads((BASE/'topic.json').read_bytes())['labels']
SOURCES = {'base': BASE/'encoder', 'large': MODELS/'frozen_v7_20261221/MacBERT'}


def read(file):
    return [json.loads(x) for x in file.read_text('utf8').splitlines() if x.strip()]


def data():
    ids = {r['orig_id'] for r in read(ML/'sentiment/v5/data/new_val.jsonl')}
    rows = read(C/'类校园语料13400.jsonl')
    h, dev = [read(H/f'topic_human_{k}.jsonl') for k in ['train', 'dev']]
    c, val = [[r for r in rows if (r['id'] in ids) == b] for b in [False, True]]
    def key(r):
        return ''.join(x for x in unicodedata.normalize('NFKC',r['text']).casefold() if x.isalnum())
    held = {key(r) for group in (dev, val, read(H/'topic_gold_test.jsonl'), read(C/'独立测试集800.jsonl')) for r in group}
    return [r for r in h if key(r) not in held], [r for r in c if key(r) not in held], dev, val


def targets(rows):
    return np.array([LABELS.index(r.get('primary_category', r.get('category'))) for r in rows])


INTENTS = ('一起去|搭子|组队|约伴', '出售|二手|转让|收一个|闲置', '求安慰|倾诉|聊聊|陪我',
           '怎么办|怎么做|求建议|该怎么|求助', '请问|几点|在哪里|有没有人知道', '分享|避坑|经验贴')


class Topic(nn.Module):
    def __init__(self, kind, init=True, multi=False):
        super().__init__()
        src = SOURCES[kind]
        cfg = BertConfig.from_json_file(str(src/'config.json'))
        self.bert = BertModel(cfg, add_pooling_layer=False)
        if init:
            weights = load_file(str(src/'model.safetensors'))
            state = {k.removeprefix('bert.'):v for k,v in weights.items()
                     if k.removeprefix('bert.').startswith(('embeddings.', 'encoder.'))}
            if 'embeddings.position_ids' not in self.bert.state_dict():
                state.pop('embeddings.position_ids', None)
            self.bert.load_state_dict(state)
        d = cfg.hidden_size
        self.head = nn.Sequential(nn.LayerNorm(d), nn.Dropout(.15), nn.Linear(d,len(LABELS)))
        if multi:
            self.aux = nn.Linear(d,len(INTENTS)+len(LABELS))

    def forward(self, ids, mask):
        x = self.bert(input_ids=ids, attention_mask=mask).last_hidden_state
        mean = (x * mask.unsqueeze(-1)).sum(1)/mask.sum(1,keepdim=True)
        pooled = .75*mean+.25*x[:,0]
        logits = self.head(pooled)
        if self.training and hasattr(self,'aux'):
            return logits,self.aux(pooled)
        return logits


def tokenize(kind, texts):
    t = BertTokenizer(vocab=str(SOURCES[kind]/'vocab.txt'))
    batch = t(texts, truncation=True, max_length=160, padding=True, return_tensors='pt')
    return batch.input_ids, batch.attention_mask


def batches(tokens, indices, size, shuffle=False):
    lens = tokens[1].sum(1).numpy()
    indices = sorted(indices, key=lambda i: lens[i]//12)
    groups = [indices[i:i+size] for i in range(0,len(indices),size)]
    if shuffle:
        random.shuffle(groups)
    for g in groups:
        n = int((lens[g].max()+7)//8)*8
        yield g, [t[g,:n].cuda() for t in tokens]


@torch.inference_mode()
def predict(model, tokens, indices):
    model.eval()
    pred = {}
    for g, x in batches(tokens, indices, 64):
        with torch.autocast('cuda',dtype=torch.bfloat16):
            z = model(*x)
        pred.update(zip(g,z.float().cpu().numpy()))
    return np.stack([pred[i] for i in indices])


def run(kind,seed,repeat,hard,epochs,multi=False):
    random.seed(seed)
    torch.manual_seed(seed)
    torch.set_num_threads(4)
    h,c,dev,val = data()
    rows = h+c+dev+val
    name = f'{kind}_{seed}'
    folder = OUT/name
    folder.mkdir(parents=True,exist_ok=False)
    print(name, list(map(len,(h,c,dev,val))), torch.cuda.get_device_name(),flush=True)
    model = Topic(kind,multi=multi)
    if multi:
        # Weak intent targets, plus secondary topics only for annotated human rows.
        aux = [[int(bool(re.search(rx,r['text']))) for rx in INTENTS]+
               [int(k in (r.get('primary_category'),r.get('secondary_category'))) for k in LABELS]
               for r in h+c]
        aux = torch.tensor(aux,dtype=torch.float32,device='cuda')
    if kind == 'large':
        model.bert.embeddings.requires_grad_(False)
        for layer in model.bert.encoder.layer[:-8]:
            layer.requires_grad_(False)
    model.cuda()
    tokens = tokenize(kind,[r['text'] for r in rows])
    y = targets(rows)
    labels = torch.tensor(y,device='cuda')
    train = list(range(len(h)+len(c))) + list(range(len(h)))*(repeat-1)
    ids = list(range(len(h)+len(c),len(rows)))
    size = 32
    opt = torch.optim.AdamW([dict(params=[p for p in model.bert.parameters() if p.requires_grad], lr=2e-5),
                             dict(params=[p for k,p in model.named_parameters() if not k.startswith('bert.')],
                                  lr=3e-4)], weight_decay=.01, fused=True)
    steps = epochs*((len(train)+size-1)//size)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda i: min((i+1)/(.08*steps),max(.05,(steps-i)/(.92*steps))))
    best = -1
    for ep in range(epochs):
        start = time.monotonic()
        random.shuffle(train)
        model.train()
        for j,(g,x) in enumerate(batches(tokens,train,size,True)):
            opt.zero_grad(set_to_none=True)
            with torch.autocast('cuda',dtype=torch.bfloat16):
                z = model(*x)
                if multi:
                    z,a = z
                ce = F.cross_entropy(z,labels[g],reduction='none')
                loss = (ce*(1-torch.exp(-ce))**hard).mean()
                if multi:
                    m = len(INTENTS)
                    bce = F.binary_cross_entropy_with_logits(a,aux[g],reduction='none')
                    mask = (torch.tensor(g,device='cuda') < len(h)).float()
                    loss += .25*bce[:,:m].mean()+.4*(bce[:,m:].mean(1)*mask).mean()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),1,error_if_nonfinite=True)
            opt.step()
            sched.step()
            if j%150==0:
                print(name,ep+1,j,round(loss.item(),4),round(time.monotonic()-start,1),flush=True)
        logits = predict(model,tokens,ids)
        p = logits.argmax(1)
        scores = [float(f1_score(a,b,average='macro')) for a,b in zip(np.split(y[ids],[len(dev)]),np.split(p,[len(dev)]))]
        score = sum(scores)/2
        print('dev',name,ep+1,scores,score,flush=True)
        if score > best:
            best = score
            save_file(model.state_dict(),str(folder/'model.safetensors'))
            np.save(folder/'dev.npy',logits)
            (folder/'info.json').write_text(json.dumps(dict(kind=kind,seed=seed,repeat=repeat,gamma=hard,epochs=epochs,best_epoch=ep+1,dev=scores,multi=multi)),'utf8')


if __name__ == '__main__':
    import sys
    variants = {'A':('base',42,4,0,4), 'B':('large',73,5,1,4), 'C':('base',2026,8,.5,4)}
    variants['D'] = ('base', 123, 3, .5, 4, True)
    for v in sys.argv[1:] or variants:
        run(*variants[v])

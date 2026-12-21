"""Compare V3 reply labels against campus-augmented classifiers."""
import json
import sys
import joblib
import numpy as np
import torch
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits
from common import ML, DATA, MODELS, LOCAL, examples, read, key, vectors, save_report

sys.path.insert(0, str(ML))
from paired_heads import score, DEVICE, ReplyBert, AutoTokenizer

LABELS = ['中性', '友善', '攻击']


def features(rows, models=MODELS, embed=vectors):
    texts = [r['text'].strip() for r in rows]
    contexts = [r.get('context', '') or '' for r in rows]
    folder = str(models/'reply_bert')
    tok = AutoTokenizer.from_pretrained(folder, local_files_only=True)
    model = ReplyBert.from_pretrained(folder, local_files_only=True).eval().to(DEVICE)
    pooled = []
    with torch.inference_mode():
        for i in range(0, len(rows), 64):
            tokens = tok(texts[i:i+64], padding=True, truncation=True, max_length=128,
                         return_tensors='pt').to(DEVICE)
            pooled.append(model.bert(**tokens)[1].cpu().numpy())
        h = np.concatenate(pooled)
        tensor = torch.tensor(h, device=DEVICE)
        values = torch.cat([model.aggression_head(tensor), model.sunshine_head(tensor)], 1).sigmoid()
    with np.load(models/'reply_linear_v3.npz') as params:
        logits = h @ params['coef'].T + params['bias']
    embeddings = embed(texts + [c[:512] + '。' + t for c, t in zip(contexts, texts)])
    single, pair = np.split(embeddings, 2)
    return logits, {'text': single, 'context': np.column_stack((single, pair)),
                    'bert': h}, values.cpu().numpy()


def classify(bundle, logits, x):
    if bundle['mode'] == 'baseline':
        return logits.argmax(1)
    probabilities = bundle['clf'].predict_proba(x[bundle['mode']])
    from scipy.special import softmax
    return (probabilities + bundle['prior'] * softmax(logits, axis=1)).argmax(1)


def train():
    groups = {name: read(DATA / f'upgrade/reply_{name}.jsonl') for name in ('augmented', 'val', 'test')}
    probe = json.loads((ML/'paired_probe.json').read_text(encoding='utf8'))['reply']
    groups['probe'] = [dict(label=LABELS[i], context=c, text=t) for i, c, t in probe]
    for i, (_, context, _, replies) in enumerate(examples()):
        split = ['train', 'train', 'dev', 'holdout'][i % 4]
        groups.setdefault(split, []).extend(dict(context=context, text=t, label=label)
                                           for t, label in zip(replies, LABELS))
    reserved = {key(r['text']) for name in ('val', 'test', 'probe', 'dev', 'holdout') for r in groups[name]}
    train_rows = [r for name in ('augmented', 'train') for r in groups.pop(name)
                  if key(r['text']) not in reserved]
    rows = train_rows + [r for group in groups.values() for r in group]
    y = np.array([LABELS.index(r['label']) for r in rows])
    logits, x, _ = features(rows)
    n = len(train_rows)
    options = {'baseline': dict(mode='baseline')}
    for mode, data in x.items():
        for c in (1, 20):
            clf = LogisticRegression(C=c, max_iter=1000).fit(data[:n], y[:n])
            for prior in (0., .5, 1.):
                options[f'{mode}-{c}-{prior}'] = dict(mode=mode, clf=clf, prior=prior)
    scores = {}
    for name, bundle in options.items():
        pred = classify(bundle, logits, x)
        start = n
        scores[name] = {}
        for group, items in groups.items():
            stop = start + len(items)
            scores[name][group] = score(y[start:stop], pred[start:stop])
            start = stop

    def objective(name):
        return sum(scores[name][g]['macro_f1'] for g in ('dev', 'val'))

    eligible = [name for name in options if all(scores[name][g]['matrix'][2][2] >=
                scores['baseline'][g]['matrix'][2][2] for g in ('dev', 'val'))]
    best = max(eligible, key=objective)
    joblib.dump(options[best], LOCAL/'reply.joblib')
    save_report('reply', dict(n_train=n, selected=best, development={k: objective(k)/2 for k in scores},
                              scores={k: scores[k] for k in ('baseline', best)}))
    print(best, scores[best], scores['baseline'])


if __name__ == '__main__':
    with threadpool_limits(2):
        train()

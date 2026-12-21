"""Fit topic classifiers. Tune only on human development and campus development."""
import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from threadpoolctl import threadpool_limits
from common import CAMPUS, HUMAN, LOCAL, MODELS, read, key, save_report, vectors

LR = MODELS / 'topic_semantic_multi/lr_v2'
import json
LABELS = json.loads((LR / 'meta.json').read_text(encoding='utf8'))['labels']


def measure(y, pred):
    return dict(n=len(y), accuracy=float(np.mean(y == pred)), macro_f1=f1_score(y, pred, average='macro'))


def train():
    from common import ML
    dev_ids = {r['orig_id'] for r in read(ML / 'sentiment/v5/data/new_val.jsonl')}
    rows = read(CAMPUS / '类校园语料13400.jsonl')
    groups = [read(HUMAN / f'topic_{suffix}.jsonl') for suffix in ('human_train', 'human_dev', 'gold_test')]
    groups += [[r for r in rows if (r['id'] in dev_ids) == dev] for dev in (False, True)]
    groups.append(read(CAMPUS / '独立测试集800.jsonl'))
    held = {key(r['text']) for i in (1, 2, 4, 5) for r in groups[i]}
    for i in (0, 3):
        groups[i] = [r for r in groups[i] if key(r['text']) not in held]
    texts = [row['text'] for group in groups for row in group]
    x = np.split(vectors(texts), np.cumsum(list(map(len, groups)))[:-1])
    y = [np.array([LABELS.index(r.get('primary_category', r.get('category'))) for r in g]) for g in groups]
    print('split', list(map(len, groups)), flush=True)
    models = {'human': joblib.load(LR / 'clf.joblib')}
    for name, weight in [('campus', 0), ('mixed', 1), ('mixed5', 5), ('mixed15', 15)]:
        indices = [0, 3] if weight else [3]
        train_x = np.concatenate([x[i] for i in indices])
        train_y = np.concatenate([y[i] for i in indices])
        sample = np.where(np.arange(len(train_y)) < (len(y[0]) if weight else 0), weight, 1)
        models[name] = LogisticRegression(C=10, max_iter=600).fit(train_x, train_y, sample_weight=sample)
    scores = {}
    for name, clf in models.items():
        scores[name] = {label: measure(y[i], clf.predict(x[i])) for label, i in [('dev', 1), ('campus_dev', 4)]}
    best = max(scores, key=lambda n: sum(v['macro_f1'] for v in scores[n].values()))
    joblib.dump(models[best], LOCAL / 'topic.joblib')
    for name, clf in models.items():
        for label, i in [('gold', 2), ('campus_test', 5)]:
            scores[name][label] = measure(y[i], clf.predict(x[i]))
    save_report('topic', dict(labels=LABELS, sizes=list(map(len, groups)), selected=best, scores=scores))
    print(best, scores[best], scores['human'])


if __name__ == '__main__':
    with threadpool_limits(2):
        train()

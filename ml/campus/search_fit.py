"""Fit search fusion weights on isolated in-memory indexes."""
import sys
import math
import numpy as np
from common import DATA, ML, CAMPUS, examples, read, save_report, vectors

sys.path.insert(0, str(ML))
from search.search_engine import SearchEngine

PROFILES = {'hybrid': (.55, .35, .10), 'vector': (1., 0., 0.),
            'semantic80': (.8, .18, .02), 'semantic90': (.9, .08, .02),
            'lexical': (.4, .58, .02)}


def rerank(hits, profile):
    if profile == 'hybrid':
        return hits
    weights = PROFILES[profile]
    return sorted(hits, key=lambda h: sum(w * h[k] for w, k in zip(
        weights, ('semantic_score', 'bm25_score', 'freshness'))), reverse=True)


def evaluate(docs, queries):
    engine = SearchEngine()
    texts = [d['title'] + ' ' + d['content'] for d in docs] + [q['query'] for q in queries]
    embeddings = dict(zip(texts, vectors(texts)))
    engine._encode = lambda batch: np.stack([embeddings[t] for t in batch])
    engine.build_from_docs(docs)
    results = {p: [] for p in PROFILES}
    for q in queries:
        hits = engine.search(q['query'], top_k=50, mode='hybrid')
        gold = set(q['relevant'])
        for profile in results:
            ranked = rerank(hits, profile)[:10]
            found = [i for i, h in enumerate(ranked) if h['post_id'] in gold]
            ideal = sum(1/math.log2(i+2) for i in range(min(len(gold), 10)))
            results[profile].append([len(found)/len(gold), sum(1/math.log2(i+2) for i in found)/ideal])
    return results


def main():
    docs = [dict(post_id=r['id'], title='', content=r['text'], category=r['category'],
                 created_ts=0, created_at=None, comment_count=0)
            for r in read(CAMPUS / '类校园语料13400.jsonl')]
    queries = [dict(query=q, relevant=[ident]) for ident, _, q, _ in examples()]
    old = DATA / 'search/eval'
    cases = {'campus': evaluate(docs, queries),
             'legacy': evaluate(read(old/'search_eval_posts.jsonl'), read(old/'search_eval_queries.jsonl'))}
    scores = {}
    for p in PROFILES:
        scores[p] = {}
        for name, case in cases.items():
            for split, values in [('dev', case[p][::2]), ('test', case[p][1::2])]:
                recall, ndcg = np.mean(values, axis=0)
                scores[p][name+'_'+split] = dict(n=len(values), recall10=recall, ndcg10=ndcg)
    best = max(PROFILES, key=lambda p: sum(scores[p][name+'_dev']['ndcg10'] for name in cases))
    print(best, scores[best], scores['hybrid'])
    save_report('search', dict(selected=best, weights=PROFILES[best], scores=scores))


if __name__ == '__main__':
    main()

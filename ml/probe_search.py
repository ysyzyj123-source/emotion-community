"""GPU text2vec + exhaustive cosine + scalar Okapi BM25. No production index writes."""
from collections import Counter
from functools import lru_cache
from math import log
from statistics import mean
import sys

from frozen_gpu import Encoder, ROOT, DATA
from search.eval_search_mixed import load, build_queries, evaluate
from search.ranking import rank_hits

sys.path.append(str(ROOT/".venv/Lib/site-packages"))
import jieba


def tokens(s):
    return [t for t in jieba.lcut(s.lower()) if t.strip()]


def main():
    gpu = Encoder()
    gpu.verify()
    docs, sem = load()
    queries = build_queries(docs, sem)
    texts = [d["title"]+" "+d["content"] for d in docs]
    n = len(texts)
    vecs = gpu.encode(texts+[q["text"] for q in queries])
    qvec = {q["text"]:v for q,v in zip(queries,vecs[n:])}
    corpus = [Counter(tokens(t)) for t in texts]
    df = Counter(t for doc in corpus for t in doc)
    idf = {t:log((n-f+.5)/(f+.5)) for t,f in df.items()}
    floor = .25*mean(idf.values())
    avg = mean(sum(d.values()) for d in corpus)
    now = max(d["created_ts"] for d in docs)
    @lru_cache(None)
    def retrieve(text,method):
        query = tokens(text)
        def bm25(doc):
            adj = 1.5*(.25+.75*sum(doc.values())/avg)
            return sum((floor if idf.get(t,0)<0 else idf.get(t,0))*doc[t]*2.5/(doc[t]+adj) for t in query)
        lexical = [bm25(d) for d in corpus]
        top = sorted(range(n),key=lambda i:(lexical[i],i),reverse=True)[:50]
        lex = {i:lexical[i] for i in top if lexical[i]>0}
        if method=="bm25":
            return [docs[i]["post_id"] for i in list(lex)[:10]]
        cos = [sum(x*y for x,y in zip(v,qvec[text])) for v in vecs[:n]]
        top = sorted(range(n),key=cos.__getitem__,reverse=True)[:50]
        vec = {i:cos[i] for i in top}
        hits = rank_hits(docs,vec,lex,method,text,10,lambda *_:"",now)
        return [r["post_id"] for r in hits]
    body = f"GPU exact cosine, scalar BM25, docs={n}, time={now}\n"+evaluate(queries,retrieve)
    print(body)
    (DATA/"upgrade").mkdir(exist_ok=True)
    (DATA/"upgrade/search_gpu.txt").write_text(body,encoding="utf8")
    gpu.close()


if __name__=="__main__":
    main()

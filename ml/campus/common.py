"""Shared offline corpus and local encoder for the campus experiments."""
import json
import hashlib
import unicodedata
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ML = HERE.parent
DATA = ML / 'data'
MODELS = DATA / 'models'
LOCAL = MODELS / 'campus_20261221'
LOCAL.mkdir(exist_ok=True)
ENCODER = (MODELS / 'hf_cache/models--shibing624--text2vec-base-chinese/snapshots'
           / '183bb99aa7af74355fb58d16edf8c13ae7c5433e')
CAMPUS = DATA / '类校园语料13400'
HUMAN = ML / 'sentiment/人工训练数据'


def read(path):
    return [json.loads(line) for line in path.read_text(encoding='utf8').splitlines() if line.strip()]


def key(text):
    return ''.join(c for c in unicodedata.normalize('NFKC', text).casefold() if c.isalnum())


def encoder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(str(ENCODER), local_files_only=True)


def save_report(name, report):
    (HERE / (name + '.json')).write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                                    allow_nan=False) + '\n', encoding='utf8')


def vectors(texts):
    digest = hashlib.sha256(json.dumps(texts, ensure_ascii=False).encode()).hexdigest()
    cache = LOCAL / (digest + '.npy')
    if not cache.exists():
        x = encoder().encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
        np.save(cache, x)
    return np.load(cache)

def examples():
    posts = {r['id']: r['text'] for r in read(CAMPUS / '类校园语料13400.jsonl')}
    rows = []
    for line in (HERE / 'examples.txt').read_text(encoding='utf8').splitlines():
        ident, data = line.split(' ', 1)
        query, neutral, kind, hostile = data.split('|')
        rows.append((ident, posts[ident], query, (neutral, kind, hostile)))
    assert len(set(r[0] for r in rows)) == len(rows) == 48
    return rows

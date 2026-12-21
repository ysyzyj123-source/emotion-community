"""Create a versioned offline snapshot, verify it and run batch inference."""
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

import joblib
from common import ENCODER, HERE, LOCAL, MODELS

FROZEN = MODELS / 'frozen_campus_20261221'
MANIFEST = HERE / 'frozen.json'


def hashes(root):
    result = {}
    for path in sorted(root.rglob('*')):
        if path.is_file():
            with path.open('rb') as stream:
                result[path.relative_to(root).as_posix()] = hashlib.file_digest(stream, 'sha256').hexdigest()
    return result


def freeze():
    if FROZEN.exists():
        raise FileExistsError('Snapshot already exists. Verify it or use a new version.')
    with tempfile.TemporaryDirectory(dir=MODELS) as temp:
        stage = Path(temp) / 'snapshot'
        stage.mkdir()
        for name in ('topic', 'reply'):
            shutil.copyfile(LOCAL / f'{name}.joblib', stage / f'{name}.joblib')
        for name in ('topic', 'search', 'reply'):
            shutil.copyfile(HERE / f'{name}.json', stage / f'{name}.json')
        shutil.copyfile(MODELS/'reply_linear_v3.npz', stage/'reply_linear_v3.npz')
        for source, name in ((MODELS/'reply_bert', 'reply_bert'), (ENCODER, 'encoder')):
            target = stage / name
            target.mkdir()
            for file in source.iterdir():
                if file.suffix == '.json' or file.name in ('model.safetensors', 'vocab.txt'):
                    shutil.copyfile(file, target/file.name)
        shutil.copytree(ENCODER/'1_Pooling', stage/'encoder/1_Pooling')
        manifest = hashes(stage)
        if MANIFEST.exists() and json.loads(MANIFEST.read_text(encoding='utf8')) != manifest:
            raise ValueError('Files differ from the recorded release')
        stage.rename(FROZEN)
        if not MANIFEST.exists():
            MANIFEST.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf8')


def verify():
    expected = json.loads(MANIFEST.read_text(encoding='utf8'))
    if hashes(FROZEN) != expected:
        raise ValueError('Frozen file check failed')
    return len(expected)


def run(request):
    from sentence_transformers import SentenceTransformer
    from reply_fit import LABELS, classify, features
    from search.search_engine import SearchEngine
    from search_fit import rerank

    verify()
    encoder = SentenceTransformer(str(FROZEN/'encoder'), local_files_only=True)

    def embed(texts):
        return encoder.encode(texts, normalize_embeddings=True, show_progress_bar=False)

    response = {}
    if request.get('topics'):
        model = joblib.load(FROZEN/'topic.joblib')
        labels = json.loads((FROZEN/'topic.json').read_text(encoding='utf8'))['labels']
        response['topics'] = [labels[i] for i in model.predict(embed(request['topics']))]
    if request.get('replies'):
        logits, x, values = features(request['replies'], FROZEN, embed)
        pred = classify(joblib.load(FROZEN/'reply.joblib'), logits, x)
        response['replies'] = [dict(label=LABELS[i], aggression=float(a), sunshine=float(s))
                               for i, (a, s) in zip(pred, values)]
    if request.get('queries'):
        import contextlib
        engine = SearchEngine()
        engine.model = encoder
        config = json.loads((FROZEN/'search.json').read_text(encoding='utf8'))
        from search_fit import PROFILES
        if list(PROFILES[config['selected']]) != config['weights']:
            raise ValueError('Ranking weights changed')
        response['search'] = []
        with contextlib.redirect_stdout(sys.stderr):
            engine.build_from_docs(request['docs'])
            for q in request['queries']:
                hits = engine.search(q, top_k=50, mode='hybrid')
                ranked = rerank(hits, config['selected'])
                response['search'].append([h['post_id'] for h in ranked[:10]])
    return response


if __name__ == '__main__':
    command = sys.argv[1]
    if command == 'freeze':
        freeze()
    if command in ('freeze', 'verify'):
        print('Verified files:', verify())
    elif command == 'predict':
        print(json.dumps(run(json.load(sys.stdin)), ensure_ascii=False))
    else:
        raise SystemExit('Use freeze, verify or predict')

"""Publish fictional campus stories to the local database with offline classifiers."""
import json, os, sys, secrets
from pathlib import Path
from collections import Counter
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
TAG = '#模拟演示 #校园故事'
source = Path(__file__).with_name('campus_stories.json')


def main():
    follow = sys.argv[1:] == ['--follow-up']
    if not follow and sys.argv[1:] != ['--publish']:
        raise SystemExit('Explicit --publish required')
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1',
                      TOKENIZERS_PARALLELISM='false', DEEPSEEK_API_KEY='')
    sys.path.insert(0,str(ROOT/'backend'))
    from app import create_app, db
    from app.models import User, Post
    from app.api import post
    from app.services.ml_service import _valence_to_score
    from app.services.nickname import valid_nickname
    from sqlalchemy.engine import make_url
    app = create_app()
    if make_url(app.config['SQLALCHEMY_DATABASE_URI']).host not in ('localhost','127.0.0.1'):
        raise SystemExit('Local MySQL only')
    app.config['ML_SEARCH_REINDEX_URL'] = None
    batch = source.with_name('campus_followup.json') if follow else source
    rows = json.loads(batch.read_text(encoding='utf8'))
    names = list(dict.fromkeys(r[0] for r in rows))
    titles = [r[2] for r in rows]
    if not all(map(valid_nickname,names)) or len(set(titles)) != len(rows):
        raise ValueError('Invalid batch')
    with app.app_context():
        if (not follow and User.query.filter(User.nickname.in_(names)).count()) or Post.query.filter(Post.title.in_(titles)).count():
            raise SystemExit('Existing name or title, refusing duplicate batch')
    sys.path.insert(0,str(ROOT/'ml/sentiment'))
    import server as sentiment
    import torch
    torch.set_num_threads(3)
    sentiment.load_model()
    sys.path.insert(0,str(ROOT/'ml/topic'))
    import fusion_classifier as fc
    fc.MODEL_NAME = str(ROOT/'ml/data/models/hf_cache/models--shibing624--text2vec-base-chinese/snapshots/183bb99aa7af74355fb58d16edf8c13ae7c5433e')
    fc.DEEPSEEK_API_KEY = ''
    predictions, topics = {}, {}
    for _,_,title,body in rows:
        d = sentiment.infer(body,allow_llm=False)
        d['score'] = _valence_to_score(d['sentiment'],d['valence'])
        predictions[body] = d
        text = title+'\n'+body
        topic,_ = fc.fusion_with_llm(text)
        topics[text] = dict(topic,model_version='topic_fusion_v3_human_lr')
    client = app.test_client()
    credentials = {name:secrets.token_urlsafe(18) for name in names}
    private = ROOT/'.tmp'/'campus-student-logins.json'
    if follow:
        credentials = json.loads(private.read_text(encoding='utf8'))
        if set(credentials)!=set(names):
            raise ValueError('Role mismatch')
    else:
        with private.open('x',encoding='utf8') as f:
            json.dump(credentials,f,ensure_ascii=False,indent=2)
    def send(path,data,headers=None):
        res = client.post('/api/'+path,json=data,headers=headers)
        if res.status_code not in (200,201) or res.json['code'] != 0:
            raise RuntimeError((path,res.status_code,res.json.get('msg')))
        return res.json['data']
    auth = {}
    for name,password in credentials.items():
        if not follow:
            send('auth/register',dict(nickname=name,password=password))
        login = send('auth/login',dict(role='student',account=name,password=password))
        auth[name] = {'Authorization':'Bearer '+login['token']}
    with patch.object(post,'analyze_sentiment',lambda text: predictions[text].copy()), patch.object(post,'analyze_topic',lambda text: topics[text].copy()):
        for name,intent,title,body in rows:
            d = send('post',dict(title=title,content=body,tags=TAG,support_intent=intent),auth[name])
            print(d['post_id'],name,d['category'],d['sentiment'],d['emotion_value'],d['emergency'],flush=True)
    with app.app_context():
        saved = Post.query.filter(Post.title.in_(titles),Post.tags==TAG,Post.status==1).all()
        assert len(saved)==len(rows)
        print(len(saved),Counter(p.sentiment_label for p in saved),sum(len(p.content) for p in saved))


if __name__ == '__main__':
    main()

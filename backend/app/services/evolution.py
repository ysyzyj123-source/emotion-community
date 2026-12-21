"""Post-scoped expression and support indices. Parameters are experimental."""
from datetime import datetime
import math
import re
from urllib.parse import urlsplit
import requests
from flask import current_app
from .. import db
from ..models import Reply, ReplyReaction, PostSupport
from ..models.evolution import EmotionEvent, EmotionSnapshot, EmotionFeedback, EmotionEvaluation
from ..utils.time_util import format_beijing
from .dynamic_sentiment import discussion, time_decay

VERSION = 'mieea-1'
MOOD = {'much_better': 1., 'better': .5, 'same': 0., 'worse': -1.}
STAGES = (24, 72, 168)
PATTERNS = {
    'vent': '听你|说说|倾听|慢慢说|陪你',
    'comfort': '抱抱|辛苦|理解|陪你|别怕|没关系',
    'advice': '建议|试试|可以|方法|第一步|不妨',
    'resonance': '我也|一样|经历过|同感|懂你',
    'joy': '恭喜|真棒|开心|祝贺|太好了',
    'experience': '补充|学到了|分享|我也|经验',
}


def clip(x, low=-1., high=1.):
    return max(low, min(high, float(x)))


def stage(post, now):
    age = (now-post.create_time).total_seconds()/3600
    return max((h for h in STAGES if age >= h), default=0)


def similarity(post, text):
    """Use only local normalized text embeddings. No external transmission."""
    url = urlsplit(current_app.config.get('ML_SEARCH_URL') or '')
    if not current_app.testing and url.hostname in ('127.0.0.1', 'localhost', '::1') and text:
        try:
            with requests.Session() as client:
                client.trust_env = False
                result = client.post(url._replace(path='/search/pair', query='', fragment='').geturl(),
                                     json={'texts': [(str(post.category_label or '')+' '+post.title+' '+post.content)[:512], text[:512]]},
                                     timeout=(.25, 1.2), allow_redirects=False)
                result.raise_for_status()
                score = float(result.json()['data']['similarity'])
                if math.isfinite(score):
                    return clip(score, 0), 'vector'
        except (ValueError, TypeError, KeyError, requests.RequestException):
            pass
    def grams(s):
        s = re.sub(r'\W+', '', s.lower())[:512]
        return {s[i:i+2] for i in range(len(s)-1)}
    a, b = grams(post.title+post.content+(post.category_label or '')), grams(text)
    overlap = len(a & b)/max(1, min(len(a),len(b)))
    return .3+.7*overlap, 'lexical'


def features(post, text, pair, intent, progress=False):
    relevance, source = pair
    polite = bool(re.fullmatch(r'(谢谢|感谢|多谢|好的|嗯嗯|收到|好哒)(你们|大家|你|啦|了|老师)?[！!。～~ ]*',text.strip()))
    explicit = bool(re.search('感觉|心情|压力|我现在|难受|轻松|好转|焦虑|开心|害怕|失落|紧张|解决了',text))
    weight = .1 if polite else .85 if progress else .7 if explicit else .3
    match = not intent or bool(re.search(PATTERNS.get(intent,'$'),text))
    return dict(relevance=round(relevance,4), source=source, weight=weight,
                match=1. if match else .65, topic=post.category_label)


def record(post, text, pair, reply=None, analysis=None):
    info = db.session.get(PostSupport,post.id)
    values = features(post,text,pair,info.intent if info else None,reply is None)
    if reply is None:
        val = analysis.get('valence')
        values.update(value=clip(val/10) if val is not None else None,
                      confidence=analysis.get('sentiment_confidence'))
    db.session.add(EmotionEvent(post_id=post.id,reply_id=reply.id if reply else None,
        kind='reply' if reply else 'progress',created=reply.create_time if reply else post.progress_at,
        features=values))


def direction(x):
    return None if x is None else 1 if x>.12 else -1 if x<-.12 else 0


def rounded(x):
    return None if x is None else round(x,4)


def calculate(post, now=None):
    now = now or datetime.utcnow()
    initial = clip(post.emotion_value/10) if post.emotion_value is not None and post.content.strip() else None
    replies = Reply.query.filter_by(post_id=post.id).filter(Reply.hidden.isnot(True)).all()
    events = EmotionEvent.query.filter_by(post_id=post.id).order_by(EmotionEvent.id).all()
    by_id = {e.reply_id:e.features for e in events if e.kind=='reply'}
    info = db.session.get(PostSupport,post.id)
    intent = info.intent if info else None
    reactions = dict(db.session.query(ReplyReaction.reply_id,db.func.count()).join(
        Reply,Reply.id==ReplyReaction.reply_id).filter(Reply.post_id==post.id).group_by(ReplyReaction.reply_id))
    responded = {r.parent_id for r in replies if r.user_id==post.user_id}
    stream = [(e.created,e.id,'progress',e.features,None) for e in events if e.kind=='progress']
    for r in replies:
        if not r.content.strip():
            continue
        f = by_id.get(r.id)
        if not f:
            # Historical replies use a deterministic fallback, never restart models on reads.
            f = features(post,r.content,(.5,'legacy'),intent)
        stream.append((r.create_time,r.id,'owner' if r.user_id==post.user_id else 'peer',f,r))
    owner = latest = baseline = initial
    last = last_owner = post.create_time
    evidence = support = 0.
    mass = float(initial is not None)
    n_owner = n_peer = substantive = 0
    points = []
    def point(at,kind,detail):
        points.append(dict(time=format_beijing(at),kind=kind,owner=rounded(owner),
                           support=rounded(math.tanh(support/3)) if n_peer else None,**detail))
    point(last,'post',{})
    for at, _, kind, f, r in sorted(stream,key=lambda x:x[:3]):
        decay = time_decay(last,at)
        support *= decay
        mass *= decay
        evidence *= decay
        last = at
        detail = {'source':f['source'],'relevance':f['relevance']}
        if kind=='peer':
            if r.result in (None,'未评估') and not (r.sunshine or r.aggression):
                continue
            score = clip((r.sunshine or 0)-(r.aggression or 0))
            bonus = min(.5,.05*((r.like_count or 0)+reactions.get(r.id,0))+
                        .2*(r.id in responded)+.2*bool(r.adopted))
            q = score*f['relevance']*f['match']*(1+bonus)
            support += q
            n_peer += 1
            detail.update(contribution=rounded(q),match=f['match'])
        else:
            v = r.ai_valence if r else f.get('value')
            if v is None:
                continue
            conf = r.ai_confidence if r else f.get('confidence')
            alpha = clip(conf if conf is not None else .5,0)*f['relevance']*f['weight']
            # Older self-expression has less influence on a substantive new observation.
            if f['weight']>.1:
                alpha = min(.9, alpha*(1+.5*(1-time_decay(last_owner,at))))
            if alpha<=0:
                continue
            last_owner = at
            latest = clip(v)
            owner = latest if owner is None else owner+alpha*(latest-owner)
            baseline = latest if baseline is None else (mass*baseline+latest)/(mass+1)
            mass += 1
            evidence += alpha
            n_owner += 1
            substantive += int(f['weight']>.1)
            detail.update(alpha=rounded(alpha),value=rounded(latest))
        point(at,kind,detail)
    decay = time_decay(last,now)
    diff = lambda x: rounded(x-initial) if x is not None and initial is not None else None
    delta = diff(owner) if substantive else None
    old = discussion(initial or 0,replies,post.user_id,now)[1]
    predictions = {'A':diff(initial),'B':diff(latest) if n_owner else None,'C':diff(old),
                   'D':diff(baseline) if n_owner else None,'E':delta}
    # Public signals only. No feedback or private notes in this state.
    observed = [p['owner'] for p in points if p['kind'] in ('post','owner','progress') and p['owner'] is not None]
    flags = []
    if post.seeking_support and not n_peer and (now-post.create_time).total_seconds()>=86400:
        flags.append('超过24小时无可评估回应')
    if len(observed)>=3 and observed[-1]<observed[-2]<observed[-3] and observed[-3]-observed[-1]>.12:
        flags.append('连续两次表达下降')
    if delta is not None and delta<-.12 and math.tanh(support*decay/3)>.35:
        flags.append('支持较多但表达下降')
    return dict(version=VERSION,flags=flags,topic=post.category_label,initial=rounded(initial),owner=rounded(owner),delta=delta,
        direction=direction(delta),support=rounded(math.tanh(support*decay/3)) if n_peer else None,
        peer_count=n_peer,owner_count=n_owner,evidence=rounded(1-math.exp(-evidence*decay)),
        predictions=predictions,points=points)


def snapshot(post, now=None):
    db.session.flush()
    now = now or datetime.utcnow()
    state = calculate(post, now)
    db.session.add(EmotionSnapshot(post_id=post.id,created=now,version=VERSION,
                                   state={k:v for k,v in state.items() if k!='points'}))
    return state


def submit(post, info, data, now):
    phase = stage(post,now)
    mood = data['mood']
    if 'stage' in data and data['stage'] != phase:
        raise ValueError('回访时间已更新，请刷新页面')
    if any(type(data.get(k,False)) is not bool for k in ('needs_help','evaluate')):
        raise ValueError('反馈参数无效')
    exists = EmotionFeedback.query.filter_by(post_id=post.id,stage=phase).first()
    if exists and mood=='skip':
        return
    # Freeze all five predictions before the new response changes any state.
    state = snapshot(post,now)
    truth = MOOD.get(mood)
    conflict = truth is not None and state['direction'] is not None and state['direction']*truth<0
    needs = mood=='need_help' or (mood!='skip' and data.get('needs_help',False))
    feedback = EmotionFeedback(post_id=post.id,created=now,stage=phase,mood=mood,
        helpful=data.get('helpful') if mood!='skip' else None,needs_help=needs,conflict=conflict)
    db.session.add(feedback)
    db.session.flush()
    if (phase and not exists and truth is not None and data.get('evaluate') and
            '#模拟演示' not in (post.tags or '') and '#校园故事' not in (post.tags or '')):
        db.session.add(EmotionEvaluation(post_id=post.id,stage=phase,feedback_id=feedback.id,
            predictions=state['predictions'],actual=truth,version=VERSION))
    if mood!='skip' or not info.mood:
        info.mood=mood
        info.helpful=feedback.helpful
    info.feedback_at=now
    if needs:
        post.seeking_support=True

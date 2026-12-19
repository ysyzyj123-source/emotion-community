from datetime import datetime, timedelta
from .. import db
from ..models import Post, PostSupport, Reply, Inbox

INTENTS = {'vent', 'comfort', 'advice', 'resonance', 'joy', 'experience'}
SEEKING = {'comfort', 'advice', 'resonance'}
MOODS = {'much_better', 'better', 'same', 'worse', 'need_help', 'skip'}
REACTIONS = {'warm', 'helpful', 'resonate'}


def state_for(post, info, responses):
    if info and info.helpful is True and post.seeking_support is not True:
        return 'helped'
    if post.seeking_support is False:
        return 'closed'
    if post.seeking_support is True:
        if responses and info and info.mood == 'need_help':
            return 'needs_more'
        return 'supporting' if responses else 'waiting'
    return None


def metadata(posts, counts, uid=None):
    infos = {i.post_id: i for i in PostSupport.query.filter(PostSupport.post_id.in_([p.id for p in posts]))}
    result = {}
    for p in posts:
        info = infos.get(p.id)
        item = {'support_intent': info.intent if info else None,
                'support_status': state_for(p, info, counts.get(p.id, {}).get('responses', 0))}
        if p.user_id == uid:
            item['checkin'] = {'mood': info.mood if info else None,
                               'helpful': info.helpful if info else None,
                               'due': bool(p.create_time and p.create_time <= datetime.utcnow()-timedelta(days=1))}
        result[p.id] = item
    return result


def deliver_checkins(uid):
    now = datetime.utcnow()
    posts = Post.query.filter(Post.user_id == uid, Post.status == 1,
                             Post.seeking_support.is_(True), Post.create_time <= now-timedelta(days=1)).with_for_update().all()
    changed = False
    for post in posts:
        info = db.session.get(PostSupport, post.id, with_for_update=True)
        if not info:
            info = PostSupport(post_id=post.id)
            db.session.add(info)
        if not info.reminded_at and not info.feedback_at:
            info.reminded_at = now
            db.session.add(Inbox(user_id=uid, post_id=post.id, kind='checkin', content='你的情绪回访可以填写了'))
            changed = True
    if changed:
        db.session.commit()

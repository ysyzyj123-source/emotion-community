"""Re-route historical posts against the new classification policy.
The DB category names are stable model keys; public names come from taxonomy.py.
Back up before updating. Model evidence and user content are preserved.
"""
import sys
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from app import create_app, db
from app.models import Category, Post, TopicResult
from app.services.taxonomy import route_topic, display_label
from config import Config

Config.AUTO_CREATE_TABLES=False
with create_app().app_context():
    cats={c.name:c for c in Category.query.all()}
    byid={c.id:c.name for c in cats.values()}
    transitions=Counter()
    for post in Post.query.all():
        old=byid.get(post.category_id,'生活')
        new=route_topic(post.title+'\n'+post.content,old,emergency=post.emergency)
        if new not in cats or new==old: continue
        transitions[old,new]+=1
        post.category_id=cats[new].id
        post.category_label=new
        for result in TopicResult.query.filter_by(post_id=post.id):
            result.category_id=post.category_id
            result.topic_label=new
    if '--apply' in sys.argv:
        db.session.commit()
    else:
        db.session.rollback()
    print('Affected posts:',sum(transitions.values()))
    for (old,new),count in transitions.items(): print(display_label(old),'->',display_label(new),count)

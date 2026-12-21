"""Isolated synthetic trajectory benchmark, never accesses production or model servers."""
from datetime import datetime, timedelta
from pathlib import Path
import statistics
import sys
import time
import tracemalloc

sys.path.insert(0,str(Path(__file__).parent/'tests'))
from test_engineering import TestConfig
from app import create_app, db
from app.models import User, Category, Post, Reply
from app.services.evolution import calculate


def run():
    with create_app(TestConfig).app_context():
        assert db.engine.dialect.name=='sqlite'
        now=datetime.utcnow()
        db.session.add_all([User(nickname='甲甲的甲甲',password='unused'),
                            User(nickname='乙乙的乙乙',password='unused'), Category(name='生活')])
        db.session.flush()
        for size in [10,100,500]:
            post=Post(user_id=1,category_id=1,title='合成',content='压力很大',
                      emotion_value=-6,create_time=now-timedelta(hours=24))
            db.session.add(post)
            db.session.flush()
            for i in range(size):
                db.session.add(Reply(post_id=post.id,user_id=1 if i%5==0 else 2,
                    content='感觉轻松' if i%5==0 else '建议试试',ai_valence=.5,
                    ai_confidence=.8,sunshine=.7,create_time=post.create_time+timedelta(minutes=i)))
            db.session.commit()
            assert len(calculate(post,now)['points'])==size+1
            timings=[]
            for _ in range(20):
                start=time.perf_counter()
                calculate(post,now)
                timings.append((time.perf_counter()-start)*1000)
            tracemalloc.start()
            calculate(post,now)
            peak=tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            print(size,'replies, median ms',round(statistics.median(timings),2),
                  'p95 ms',round(sorted(timings)[18],2),'Python peak KiB',round(peak/1024))


if __name__=='__main__':
    run()

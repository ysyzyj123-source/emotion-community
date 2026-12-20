from datetime import datetime, timedelta
from unittest import TestCase
from unittest.mock import patch
from flask_jwt_extended import create_access_token
from app import create_app, db
from app.models import User, Category, Post, PostSupport, Reply, Inbox, ReplyReaction, Teacher
from app.utils.auth_util import teacher_session_version
from app.services.taxonomy import LABELS, display_label, route_topic
from test_engineering import TestConfig


class MutualSupportTests(TestCase):
    def setUp(self):
        self.app=create_app(TestConfig)
        self.ctx=self.app.app_context();self.ctx.push()
        db.session.add_all([User(nickname='测试的甲甲',password='unused'),User(nickname='测试的乙乙',password='unused'),Teacher(job_no='T1',name='测试老师',password='unused')]+[Category(name=k) for k in LABELS])
        db.session.commit()
        self.client=self.app.test_client()

    def tearDown(self):
        db.session.remove();db.drop_all();db.engine.dispose();self.ctx.pop()

    def call(self,method,path,uid=1,role='student',data=None,status=200):
        claims={'version':teacher_session_version(db.session.get(Teacher,uid))} if role=='teacher' else {}
        response=self.client.open('/api/'+path,method=method,json=data,headers={'Authorization':'Bearer '+create_access_token(identity=f'{role}:{uid}',additional_claims=claims)})
        self.assertEqual(response.status_code,status,response.json)
        return response.json.get('data')

    def post(self,**kw):
        defaults=dict(user_id=1,category_id=1,title='考研困扰',content='期末焦虑',seeking_support=True,create_time=datetime.utcnow()-timedelta(days=2))
        p=Post(**(defaults|kw));db.session.add(p);db.session.commit();return p.id

    def test_prewarm_local_only(self):
        self.app.config.update(ML_SENTIMENT_URL="http://127.0.0.1:5051/predict",
                               ML_TOPIC_URL="http://127.0.0.1:5052/predict",
                               ML_SEARCH_URL="https://example.org/search")
        with patch('app.api.post.requests.Session.post') as send:
            self.call('POST','post/warm/publish',status=202)
            self.call('POST','post/warm/search',status=202)
            self.call('POST','post/warm/invalid',status=403)
            self.assertEqual([c.args[0] for c in send.call_args_list],
                             ['http://127.0.0.1:5051/internal/warm','http://127.0.0.1:5052/internal/warm'])

    def test_checkin_and_private_feedback(self):
        pid=self.post()
        for _ in range(2): self.call('GET','user/unread')
        self.assertEqual(Inbox.query.filter_by(kind='checkin').count(),1)
        self.call('PUT',f'post/{pid}/checkin',uid=2,data={'mood':'better'},status=404)
        self.call('PUT',f'post/{pid}/checkin',role='teacher',data={'mood':'better'},status=403)
        self.call('PUT',f'post/{pid}/checkin',data={'mood':'better','helpful':True})
        self.assertEqual(self.call('GET',f'post/{pid}')['checkin']['mood'],'better')
        self.assertNotIn('checkin',self.call('GET',f'post/{pid}',uid=2))
        self.call('PUT',f'post/{pid}/progress',data={'seeking_support':False})
        self.assertEqual(self.call('GET',f'post/{pid}',uid=2)['support_status'],'helped')
        self.call('PUT',f'post/{pid}/checkin',data={'mood':'skip'})
        self.assertEqual(db.session.get(PostSupport,pid).mood,'better')

    def test_reactions_no_self_or_duplicate(self):
        pid=self.post();r=Reply(post_id=pid,user_id=2,content='我理解你的感受');db.session.add(r);db.session.commit();rid=r.id
        path=f'reply/{rid}/reaction/warm'
        self.call('PUT',path,uid=2,status=403)
        self.call('PUT',path);self.call('PUT',path)
        self.assertEqual(ReplyReaction.query.count(),1)
        row=self.call('GET',f'reply/post/{pid}')['items'][0]
        self.assertEqual(row['reactions'],{'warm':1});self.assertEqual(row['my_reactions'],['warm'])
        self.call('DELETE',path);self.assertEqual(ReplyReaction.query.count(),0)

    def test_resonance_filters_and_dashboard(self):
        source=self.post();good=self.post(user_id=2);hidden=self.post(status=0);urgent=self.post(emergency='紧急');demo=self.post(tags='#模拟演示')
        with patch('app.api.search.ml_search',return_value=([{'post_id':i} for i in (source,hidden,urgent,good)],4)):
            result=self.call('GET',f'search/resonance?post_id={source}')
        self.assertEqual([r['post_id'] for r in result['items']],[good])
        db.session.add(Reply(post_id=good,user_id=1,content='你可以的'));db.session.add(PostSupport(post_id=good,intent='advice',mood='better',helpful=True));db.session.commit()
        stats=self.call('GET','dashboard/support-stats?sample=demo',role='teacher')
        self.assertEqual(stats['seeking_posts'],1)
        self.assertEqual(self.call('GET','dashboard/post-stats?sample=demo',role='teacher')['posts'],1)
        self.assertEqual(sum(self.call('GET','dashboard/topic-distribution?sample=demo',role='teacher')['values']),1)
        self.assertEqual(self.call('GET','dashboard/post-stats?sample=real',role='teacher')['posts'],3)
        stats=self.call('GET','dashboard/support-stats?sample=real',role='teacher')
        self.assertEqual(stats['helped'],1);self.assertEqual(stats['improved'],1);self.assertEqual(stats['seeking_replied'],1)

    def test_taxonomy(self):
        self.assertEqual(len(set(LABELS.values())),12)
        for category in LABELS:
            self.assertEqual(display_label(route_topic('室友矛盾，我终于走出低谷',category,'comfort','紧急')),category)

    def test_recovery_is_not_generic_chat(self):
        from app.services.community import support_filter
        chat_id=Category.query.filter_by(name='闲聊').one().id
        self.post(category_id=chat_id,title='普通闲聊',content='今天吃什么')
        recovery=self.post(title='变化',content='我终于慢慢好起来')
        self.post(title='变化',content='我终于慢慢好起来',emergency='紧急')
        self.assertEqual([p.id for p in support_filter(Post.query,'recovery').all()],[recovery])

    def test_publish_explicit_intent(self):
        from unittest.mock import Mock
        self.call('POST','post',data={'title':'考试','content':'复习压力','support_intent':'unknown'},status=400)
        analysis={'sentiment':'负向','emergency':'正常','valence':-4,'final_valence':-.4,'final_sentiment':'负向'}
        from threading import Barrier
        gate = Barrier(2, timeout=3)

        def concurrent(value):
            def analyze(text):
                gate.wait()
                return value
            return analyze

        with patch('app.api.post.analyze_sentiment',side_effect=concurrent(analysis)),patch('app.services.sentiment_fusion.sentiment_fusion',return_value=analysis),patch('app.services.risk_recheck.apply_risk_recheck',return_value=analysis),patch('app.api.post.analyze_topic',side_effect=concurrent({'final_category':'学业'})),patch('app.services.review.queue_review',return_value=False),patch('threading.Thread',return_value=Mock()):
            data=self.call('POST','post',data={'title':'考试','content':'复习压力','support_intent':'comfort'},status=201)
        pid=data['post_id']; p=db.session.get(Post,pid)
        self.assertTrue(p.seeking_support)
        self.assertEqual(data['category'],'学业')
        self.assertEqual(self.call('GET',f'post/{pid}',uid=2)['support_intent'],'comfort')

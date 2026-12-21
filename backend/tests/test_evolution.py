from datetime import datetime, timedelta
from unittest import TestCase
from unittest.mock import patch
import test_mutual_support as base
from app import db
from app.models import Post, Reply, SupportCase, EmotionEvaluation, EmotionFeedback, EmotionSnapshot
from app.services.evolution import calculate, features, stage, submit
from app.api.evolution import metrics


class EvolutionTests(TestCase):
    setUp = base.MutualSupportTests.setUp
    tearDown = base.MutualSupportTests.tearDown
    post = base.MutualSupportTests.post
    call = base.MutualSupportTests.call

    def test_only_peer(self):
        pid=self.post(emotion_value=-8)
        db.session.add(Reply(post_id=pid,user_id=2,content='我理解你',sunshine=1,ai_valence=.9))
        db.session.commit()
        s=self.call('GET',f'post/{pid}/evolution')
        self.assertEqual(s['owner'],-.8)
        self.assertIsNone(s['direction'])
        self.assertGreater(s['support'],0)
        self.call('GET',f'post/{pid}/evolution',uid=2,status=403)
        self.call('GET','post/evolution/evaluation',role='teacher',status=403)

    def test_stage_and_consent(self):
        pid=self.post(emotion_value=-8)
        p=db.session.get(Post,pid)
        for hour,expected in [(23,0),(24,24),(71,24),(72,72),(168,168)]:
            self.assertEqual(stage(p,p.create_time+timedelta(hours=hour)),expected)
        db.session.add(Reply(post_id=pid,user_id=1,content='我现在感觉好多了',ai_confidence=1,ai_valence=.9))
        db.session.add(SupportCase(student_id=1,teacher_id=1,status='active',origin='request',introduction='test'))
        db.session.commit()
        path=f'post/{pid}/checkin'
        self.call('PUT',path,data={'mood':'better','stage':72},status=400)
        self.call('PUT',path,data={'mood':'worse','stage':24,'evaluate':True,'needs_help':True})
        self.call('PUT',path,data={'mood':'better','evaluate':True})
        self.assertEqual(EmotionEvaluation.query.one().actual,-1)
        self.assertTrue(EmotionFeedback.query.first().conflict)
        self.assertEqual(EmotionFeedback.query.count(),2)
        self.assertEqual(self.call('GET',f'post/{pid}/evolution')['cases'][0]['id'],1)
        self.assertEqual(self.call('GET',f'post/{pid}/evolution',role='teacher')['feedback'],[])
        self.call('PUT',f'post/{pid}/evolution/share',data={'feedback_id':1,'case_id':1})
        self.assertEqual(len(self.call('GET','post/evolution/shared',role='teacher')),1)
        self.assertEqual(len(self.call('GET',f'post/{pid}/evolution',role='teacher')['feedback']),1)
        self.call('PUT',f'post/{pid}/evolution/share',data={'feedback_id':1,'case_id':None})
        self.assertEqual(self.call('GET','post/evolution/shared',role='teacher'),[])
        p.create_time-=timedelta(days=2)
        db.session.commit()
        self.assertTrue(self.call('GET',f'post/{pid}')['checkin']['due'])
        self.call('PUT',path,data={'mood':'skip'})
        self.assertEqual(EmotionEvaluation.query.count(),1)

    def test_demo_and_no_consent(self):
        for tag,consent in [('#模拟演示',True),('#校园故事',True),(None,False)]:
            pid=self.post(tags=tag)
            self.call('PUT',f'post/{pid}/checkin',data={'mood':'same','evaluate':consent})
        self.assertEqual(EmotionEvaluation.query.count(),0)

    def test_progress_clear_and_polite(self):
        pid=self.post(emotion_value=-8)
        p=db.session.get(Post,pid)
        self.assertLess(features(p,'谢谢你',(.8,'vector'),'comfort')['weight'],
                        features(p,'我现在轻松了',(.8,'vector'),'comfort')['weight'])
        with patch('app.api.post.analyze_sentiment',return_value={'valence':7,'sentiment_confidence':1}):
            self.call('PUT',f'post/{pid}/progress',data={'text':'我现在感觉轻松了'})
        self.assertGreater(calculate(p)['delta'],0)
        self.call('PUT',f'post/{pid}/progress',data={'text':''})
        self.assertIsNone(calculate(p)['delta'])
        self.assertEqual(EmotionSnapshot.query.count(),2)

    def test_mute_and_reminder_windows(self):
        pid=self.post()
        self.call('PUT',f'post/{pid}/evolution/reminders',data={'muted':True})
        self.call('GET','user/unread')
        self.assertFalse(self.call('GET',f'post/{pid}')['checkin']['due'])
        self.call('PUT',f'post/{pid}/evolution/reminders',data={'muted':False})
        self.call('GET','user/unread')
        self.assertTrue(self.call('GET',f'post/{pid}')['checkin']['due'])

    def test_only_thanks_is_insufficient(self):
        pid=self.post(emotion_value=-9)
        db.session.add(Reply(post_id=pid,user_id=1,content='谢谢你',ai_confidence=1,ai_valence=.99))
        db.session.commit()
        self.assertIsNone(calculate(db.session.get(Post,pid))['direction'])

    def test_feedback_metrics(self):
        self.assertEqual(metrics([]),{'n':0})
        self.assertEqual(metrics([(-.2,-1),(0,0),(.4,.5)])['macro_f1'],1)
        self.assertIsNone(metrics([(0,0)])['recall'])

    def test_hidden_and_time_decay(self):
        pid=self.post()
        p=db.session.get(Post,pid)
        r=Reply(post_id=pid,user_id=2,content='试试',sunshine=.8)
        db.session.add(r);db.session.commit()
        self.assertGreater(calculate(p)['support'],calculate(p,datetime.utcnow()+timedelta(hours=24))['support'])
        r.hidden=True
        self.assertIsNone(calculate(p)['support'])

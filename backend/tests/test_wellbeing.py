"""Private wellbeing regression: SQLite, no network or production data."""
from datetime import date, timedelta
from unittest import TestCase
from unittest.mock import patch
from flask_jwt_extended import create_access_token
from app import create_app, db
from app.models import Admin, User, Category, Post, Reply, WarningRecord, PointRecord, Inbox, Teacher
from app.utils.auth_util import admin_session_version, teacher_session_version
from app.models.wellbeing import FutureLetter, MoodDay
from test_engineering import TestConfig
from app.api.wellbeing import today


class WellbeingTests(TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.session.add_all([Admin(username="testadmin",password="unused"), User(nickname="owner", password="unused"), User(nickname="guest", password="unused"), Category(name="生活"), Teacher(job_no="T1", name="测试老师", password="unused")])
        db.session.commit()
        db.session.add(Post(user_id=1, category_id=1, title="公开", content="正文"))
        db.session.commit()
        db.session.add(Reply(post_id=1, user_id=1, content="温暖回复"))
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.ctx.pop()

    def call(self, method, path, data=None, uid=1, role="student", status=200):
        claims = {"version": admin_session_version(db.session.get(Admin,uid))} if role == "admin" else {"version": teacher_session_version(db.session.get(Teacher,uid))} if role == "teacher" else {}
        token = create_access_token(identity=f"{role}:{uid}", additional_claims=claims)
        res = self.client.open("/api/"+path, method=method, json=data, headers={"Authorization": "Bearer "+token})
        self.assertEqual(res.status_code,status,res.json)
        return res.json.get("data")

    def test_mood_privacy_and_correction(self):
        d=today().isoformat()
        path="wellbeing/moods/"+d
        self.call("PUT",path,{"weather":"rain"})
        with patch("app.api.wellbeing.analyze_sentiment",return_value={"sentiment":"负向","emergency":"紧急"}) as ai:
            self.call("PUT",path,{"diary":"私人文字","analyze":True})
            ai.assert_called_once_with("私人文字")
        self.call("PUT",path,{"weather":"sunny"})
        row=self.call("GET","wellbeing/moods")["items"][0]
        self.assertEqual((row["weather"],row["ai_label"],row["diary"]),("sunny","负向","私人文字"))
        self.assertEqual(self.call("GET","wellbeing/moods",uid=2)["items"],[])
        self.call("GET","wellbeing/moods",role="teacher",status=403)
        self.call("GET","wellbeing/moods",role="admin",status=403)
        self.call("PUT",path,{"weather":"bad"},status=400)
        self.call("DELETE",path)
        self.assertEqual(self.call("GET","wellbeing/moods")["items"][0]["weather"],"sunny")
        self.call("PUT",path,{"weather":None})
        self.call("DELETE",path)
        self.assertEqual(MoodDay.query.count(),0)
        self.assertEqual(WarningRecord.query.count(),0)
        self.assertEqual(PointRecord.query.count(),0)

    def test_letters_sealed_and_delivered_once(self):
        future=today()+timedelta(days=1)
        letter=self.call("POST","wellbeing/letters",{"title":"秘密","content":"信件正文","open_day":future.isoformat()})["id"]
        item=self.call("GET","wellbeing/letters")["items"][0]
        self.assertIsNone(item["content"]); self.assertIsNone(item["title"])
        self.assertEqual(self.call("GET","wellbeing/letters",uid=2)["items"],[])
        self.call("DELETE",f"wellbeing/letters/{letter}",uid=2,status=404)
        with patch("app.api.wellbeing.today",return_value=future):
            for _ in range(2):
                self.assertEqual(self.call("GET","user/unread")["count"],1)
            self.assertEqual(self.call("GET","wellbeing/letters")["items"][0]["content"],"信件正文")
            row=self.call("GET","user/activity/messages")["items"][0]
            self.assertEqual(row["kind"],"future_letter")
            self.assertIsNone(row["post_id"])
            self.call("PUT","user/messages/read",{"id":row["id"]})
            self.assertEqual(self.call("GET","user/unread")["count"],0)
        self.call("DELETE",f"wellbeing/letters/{letter}")
        self.assertEqual(FutureLetter.query.count(),0)

    def test_hugs_anonymous_idempotent_no_points(self):
        path="wellbeing/hugs/1"
        self.call("PUT",path,{"kind":"hug"},status=403)
        for kind in ("hug","hug","listen"):
            result=self.call("PUT",path,{"kind":kind},uid=2)
        self.assertEqual(result["counts"]["listen"],1)
        self.assertEqual(result["counts"]["hug"],0)
        owner=self.call("GET",path)
        self.assertIsNone(owner["mine"])
        self.assertEqual(set(owner),{"mine","counts"})
        self.call("DELETE",path,uid=2)
        for retired in ("company","resonate"):
            self.call("PUT",path,{"kind":retired},uid=2,status=400)
        self.call("PUT",path,{"kind":"encourage"},uid=2)
        self.assertEqual(Inbox.query.filter_by(kind="hug").count(),1)
        self.assertEqual(PointRecord.query.count(),0)

    def test_warm_favorites_private_and_visibility(self):
        path="wellbeing/favorites/1"
        for folder in ("鼓励","陪伴"):
            self.call("PUT",path,{"folder":folder},uid=2)
        self.assertEqual(self.call("GET","wellbeing/favorites")["items"],[])
        items=self.call("GET","wellbeing/favorites",uid=2)["items"]
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]["folder"],"陪伴")
        db.session.get(Reply,1).hidden=True
        db.session.commit()
        item=self.call("GET","wellbeing/favorites",uid=2)["items"][0]
        self.assertIsNone(item["content"]);self.assertIsNone(item["post_id"])
        self.call("PUT",path,{},status=404)
        self.call("DELETE",path,uid=2)
        self.assertEqual(self.call("GET","wellbeing/favorites",uid=2)["items"],[])
        self.assertEqual(PointRecord.query.count(),0)

    def test_triple_and_grants(self):
        path='wellbeing/hugs/1'
        for _ in range(2):
            result=self.call('PUT',path,{'kind':'triple'},uid=2)
            self.assertEqual((result['mine'],result['counts']),('triple',{'hug':1,'listen':1,'encourage':1}))
        self.call('PUT',path,{'kind':'listen'},uid=2,status=409)
        self.call('DELETE',path,uid=2,status=409)
        result=self.call('GET',path,uid=2)
        self.assertEqual((result['mine'],result['counts']),('triple',{'hug':1,'listen':1,'encourage':1}))
        self.assertEqual(db.session.get(User,1).points,2)
        records=self.call('GET','user/points/records')['items']
        self.assertEqual([r['remark'] for r in records],['收到三连关怀'])
        path='admin/users/1/rewards'
        grant=dict(points=10,credits=3,token='test-grant-123456789')
        self.call('POST',path,grant,role='teacher',status=403)
        result=self.call('POST',path,grant,role='admin')
        self.assertEqual((result['points'],result['credits']),(12,3))
        self.call('POST',path,grant,role='admin',status=409)

    def test_admin_reward_adjustments_allow_deductions(self):
        from app.models import PointRecord
        from app.models.incentive import HelpCredit
        path='admin/users/1/rewards'
        self.call('POST',path,dict(points=10,credits=3,token='test-grant-123456789'),role='admin')
        result=self.call('POST',path,dict(points=-5,credits=-2,token='test-modify-123456789'),role='admin')
        self.assertEqual((result['points'],result['credits'],result['earned']),(5,1,1))
        self.assertEqual(HelpCredit.query.filter_by(recipient_id=1).count(),1)
        recs=PointRecord.query.filter_by(user_id=1,action='admin_grant').order_by(PointRecord.id).all()
        self.assertEqual([(r.change,r.remark) for r in recs],[(10,'管理员发放'),(-5,'管理员扣除')])
        # 同一 token 重试应在余额校验前判重，返回 409。
        self.call('POST',path,dict(points=-5,credits=-2,token='test-modify-123456789'),role='admin',status=409)
        # 不能扣成负积分或负可用认可；余额保持不变。
        self.call('POST',path,dict(points=-6,credits=0,token='test-over-points-123456789'),role='admin',status=400)
        self.call('POST',path,dict(points=0,credits=-2,token='test-over-credits-123456789'),role='admin',status=400)
        after=self.call('GET',path,role='admin')
        self.assertEqual((after['points'],after['credits']),(5,1))
        # 非整数或全零修改无效。
        self.call('POST',path,dict(points=1.5,credits=0,token='test-float-123456789'),role='admin',status=400)
        self.call('POST',path,dict(points=0,credits=0,token='test-zero-123456789'),role='admin',status=400)

    def test_points_rules_include_all_automatic_methods_and_triple_uses_rule(self):
        expected={'post':'发布帖子','reply':'有效回复','warm_reply':'温暖回应','post_replied':'帖子收到回复',
                  'adopted':'回复被采纳','reply_liked':'回复获赞','triple_hug':'收到三连关怀'}
        rules=self.call('GET','admin/config/points',role='admin')['rules']
        self.assertEqual({r['action']:r['label'] for r in rules},expected)
        by={r['action']:r['points'] for r in rules}
        self.assertEqual(by,{'post':5,'reply':2,'warm_reply':1,'post_replied':3,'adopted':8,'reply_liked':3,'triple_hug':2})
        self.call('PUT','admin/manage/points/triple_hug',{'points':7},role='admin')
        updated={r['action']:r['points'] for r in self.call('GET','admin/config/points',role='admin')['rules']}
        self.assertEqual(updated['triple_hug'],7)
        self.call('PUT','wellbeing/hugs/1',{'kind':'triple'},uid=2)
        self.assertEqual(db.session.get(User,1).points,7)
        rec=PointRecord.query.filter_by(user_id=1,action='triple_hug').one()
        self.assertEqual(rec.change,7)

    def test_point_remark_display_hides_post_ids(self):
        from app.services.point_service import display_remark
        cases={
            '收到三连关怀 #290':'收到三连关怀',
            '回复帖子 #290':'回复帖子',
            '温暖回应 #290':'温暖回应',
            '发布帖子 #290':'发布帖子',
            '帖子 #290 收到回复':'帖子收到回复',
            '你的回复获得了赞 · 帖子 #290':'你的回复获得了赞',
            '兑换月亮邮差':'兑换月亮邮差',
            '管理员发放':'管理员发放',
        }
        for raw,want in cases.items():
            self.assertEqual(display_remark(raw),want)

    def test_staff_scores(self):
        path='post/1/scores'
        self.call('GET',path,status=403)
        data=self.call('GET',path,role='teacher')
        update=dict(value=-5,previous=data['value'],reply_id=None)
        self.call('PUT',path,update,role='teacher')
        self.call('PUT',path,update,role='admin',status=409)
        change=dict(value=1.3,previous=data['replies'][0]['value'],reply_id=1)
        self.call('PUT',path,change,role='teacher',status=400)
        change['value']=0.8
        result=self.call('PUT',path,change,role='admin')
        self.assertEqual(result['replies'][0]['value'],0.8)
        self.assertEqual(result['value'],-5)
        db.session.get(Post,1).status=3
        db.session.commit()
        for role in ('teacher','admin'):
            self.call('GET',path,role=role,status=404)
            self.call('PUT',path,change,role=role,status=404)

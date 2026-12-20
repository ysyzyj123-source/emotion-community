"""Consent, isolation, state transitions and appointment checks; no live data."""
from datetime import datetime, timedelta, timezone
from unittest import TestCase
from flask_jwt_extended import create_access_token
from app import create_app, db
from app.models import Admin, User, Teacher, Category, Post, Reply, WarningRecord, PointRecord, Inbox
from app.utils.auth_util import admin_session_version, teacher_session_version
from app.models.support import ConsultationSlot, SupportCase, SupportMessage
from test_engineering import TestConfig


class SupportTests(TestCase):
    def setUp(self):
        self.app=create_app(TestConfig)
        self.ctx=self.app.app_context()
        self.ctx.push()
        db.session.add_all([
            Admin(username="testadmin",password="unused"),
            User(nickname="学生甲",password="unused"), User(nickname="学生乙",password="unused"),
            Teacher(job_no="T1",name="老师甲",password="unused"), Teacher(job_no="T2",name="老师乙",password="unused"),
            Category(name="生活")
        ])
        db.session.commit()
        db.session.add(Post(user_id=1,category_id=1,title="测试帖子",content="公开测试"))
        db.session.commit()
        db.session.add(Reply(user_id=2,post_id=1,content="测试回复"))
        db.session.commit()
        db.session.add(WarningRecord(post_id=1,reply_id=1,emergency="关注",status="pending"))
        db.session.commit()
        self.client=self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.ctx.pop()

    def call(self,method,path,data=None,role="student",uid=1,status=200):
        claims={"version":admin_session_version(db.session.get(Admin,uid))} if role=="admin" else {"version":teacher_session_version(db.session.get(Teacher,uid))} if role=="teacher" else {}
        token=create_access_token(identity=f"{role}:{uid}",additional_claims=claims)
        r=self.client.open("/api/support/"+path,method=method,json=data,headers={"Authorization":"Bearer "+token})
        self.assertEqual(r.status_code,status,r.json)
        return r.json.get("data")

    def create_case(self):
        return self.call("POST","cases",{"teacher_id":1,"introduction":"私人求助"})["id"]

    def test_request_consent_messages_and_feedback(self):
        case=self.create_case()
        path=f"cases/{case}"
        self.assertEqual(self.call("GET",path,role="teacher")["student"], "学生甲")
        db.session.get(User,1).nickname = "星空的海洋"
        db.session.commit()
        self.assertEqual(self.call("GET",path)["student"], "星空的海洋")
        self.assertEqual(self.call("GET","cases",role="teacher")["items"][0]["student"], "星空的海洋")
        self.call("POST","cases",{"teacher_id":1,"introduction":"重复"},status=409)
        self.call("GET",path,uid=2,status=404)
        self.call("GET",path,role="teacher",uid=2,status=404)
        self.call("GET",path,role="admin",status=403)
        self.call("POST",path+"/messages",{"content":"不应发送"},status=409)
        self.call("PUT",path+"/status",{"action":"accept"},status=409)
        self.assertEqual(self.call("GET","summary",role="teacher"),dict(count=1,cases=1,bookings=0))
        self.call("PUT",path+"/status",{"action":"accept"},role="teacher")
        self.call("POST",path+"/messages",{"content":"我想谈谈困扰"})
        self.call("POST",path+"/messages",{"content":"我愿意倾听"},role="teacher")
        self.call("PUT",path+"/note",{"note":"仅教师记录"},role="teacher")
        detail=self.call("GET",path)
        self.assertEqual([x["sender"] for x in detail["messages"]],["student","teacher"])
        self.assertNotIn("teacher_note",detail)
        self.assertNotIn("student_id",detail)
        self.assertEqual(self.call("GET",path,role="teacher")["teacher_note"],"仅教师记录")
        self.assertEqual(self.call("GET","summary")["count"],1)
        self.call("PUT",path+"/read")
        self.assertEqual(self.call("GET","summary")["count"],0)
        self.call("PUT",path+"/feedback",{"rating":5},status=400)
        self.call("PUT",path+"/status",{"action":"close"})
        self.call("POST",path+"/messages",{"content":"已关闭"},status=409)
        self.call("PUT",path+"/feedback",{"rating":4,"feedback":"有帮助"})
        self.call("PUT",path+"/feedback",{"rating":5},status=400)
        self.assertEqual(self.call("GET",path,role="teacher")["rating"],4)
        self.assertEqual(PointRecord.query.count(),0)

    def test_invitation_requires_review_targets_reply_author_and_can_decline(self):
        self.call("POST","invitations/1",{"introduction":"关怀"},role="teacher",status=403)
        w=db.session.get(WarningRecord,1)
        w.handled_by=1;w.review_outcome="关注";w.status="following"
        db.session.commit()
        self.call("POST","invitations/1",{"introduction":"越权"},role="teacher",uid=2,status=403)
        case=self.call("POST","invitations/1",{"introduction":"关怀邀请"},role="teacher")["id"]
        self.assertEqual(db.session.get(SupportCase,case).student_id,2)
        self.call("GET",f"cases/{case}",status=404)
        invited=self.call("GET",f"cases/{case}",uid=2)
        self.assertNotEqual(self.call("GET",f"cases/{case}",role="teacher")["student"],"学生乙")
        self.assertNotIn("warning_id",invited)
        self.call("PUT",f"cases/{case}/status",{"action":"accept"},role="teacher",status=409)
        self.call("PUT",f"cases/{case}/status",{"action":"decline"},uid=2)
        self.call("POST",f"cases/{case}/messages",{"content":"不应发送"},role="teacher",status=409)
        self.call("POST","invitations/1",{"introduction":"重复关怀"},role="teacher",status=409)
        self.assertEqual(db.session.get(WarningRecord,1).status,"following")
        self.assertEqual(Inbox.query.filter_by(user_id=2,kind="support").count(),1)

    def test_invitation_accept_and_private_records(self):
        w=db.session.get(WarningRecord,1)
        w.handled_by=1;w.review_outcome="紧急";w.status="following"
        db.session.commit()
        case=self.call("POST","invitations/1",{"introduction":"愿意聊聊吗"},role="teacher")["id"]
        path=f"cases/{case}"
        self.call("PUT",path+"/status",{"action":"accept"},uid=2)
        self.call("POST",path+"/messages",{"content":"你好"},uid=2)
        self.call("POST",path+"/messages",{"content":"你好同学"},role="teacher")
        self.assertEqual(SupportMessage.query.count(),2)
        self.assertEqual(self.call("GET",path,uid=2)["status"],"active")
        self.assertEqual(WarningRecord.query.count(),1)

    def test_appointment_availability_double_booking_and_transitions(self):
        starts=(datetime.now(timezone.utc)+timedelta(days=2)).replace(minute=0,second=0,microsecond=0).isoformat()
        slot=self.call("POST","slots",{"starts_at":starts,"mode":"校内咨询室"},role="teacher")["id"]
        other=self.call("POST","slots",{"starts_at":starts,"mode":"线上"},role="teacher",uid=2)["id"]
        self.call("POST","slots",{"starts_at":starts,"mode":"重复"},role="teacher",status=409)
        self.assertEqual(len(self.call("GET","slots")["items"]),2)
        booking=self.call("POST","bookings",{"slot_id":slot,"reason":"私密预约原因"})["id"]
        self.assertEqual(self.call("GET","summary",role="teacher"),dict(count=1,cases=0,bookings=1))
        self.call("POST","bookings",{"slot_id":slot},uid=2,status=409)
        self.call("POST","bookings",{"slot_id":other},status=409)
        self.assertEqual(self.call("GET","bookings",uid=2)["items"],[])
        self.assertEqual(self.call("GET","bookings",role="teacher",uid=2)["items"],[])
        self.call("DELETE",f"slots/{slot}",role="teacher",status=409)
        self.call("PUT",f"bookings/{booking}/status",{"action":"confirm"},status=409)
        self.call("PUT",f"bookings/{booking}/status",{"action":"confirm"},role="teacher",uid=2,status=404)
        self.call("PUT",f"bookings/{booking}/status",{"action":"confirm"},role="teacher")
        self.assertEqual(self.call("GET","bookings")["items"][0]["status"],"confirmed")
        self.assertEqual(Inbox.query.filter_by(kind="support_booking").count(),1)
        self.call("PUT",f"bookings/{booking}/status",{"action":"complete"},role="teacher",status=409)
        self.call("PUT",f"bookings/{booking}/status",{"action":"cancel"})
        again=self.call("POST","bookings",{"slot_id":slot},uid=2)["id"]
        self.call("PUT",f"bookings/{again}/status",{"action":"confirm"},role="teacher")
        db.session.get(ConsultationSlot,slot).starts_at=datetime.utcnow()-timedelta(hours=1)
        db.session.commit()
        self.call("PUT",f"bookings/{again}/status",{"action":"complete"},role="teacher")
        self.assertEqual(self.call("GET","bookings",uid=2)["items"][0]["status"],"completed")

    def test_teacher_response_and_presence(self):
        self.call("POST","responses/1",{"content":"冒充"},status=403)
        response=self.call("POST","responses/1",{"content":"专业回应"},role="teacher")["id"]
        item=self.call("GET","responses/1")["items"][0]
        self.assertEqual(item["teacher"],"老师甲")
        self.assertFalse(item["can_delete"])
        self.call("DELETE",f"responses/item/{response}",role="teacher",uid=2,status=404)
        self.assertEqual(Inbox.query.filter_by(kind="teacher_reply",post_id=1).count(),1)
        db.session.get(Post,1).status=0
        db.session.commit()
        self.call("GET","responses/1",status=404)
        self.call("DELETE",f"responses/item/{response}",role="teacher")
        self.call("GET","summary",role="teacher")
        self.assertTrue(self.call("GET","teachers")["items"][0]["online"])
        self.assertEqual(PointRecord.query.count(),0)

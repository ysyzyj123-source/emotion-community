import unittest
from unittest.mock import patch
from flask_jwt_extended import create_access_token
from werkzeug.security import generate_password_hash, check_password_hash
from app import create_app, db
from app.models import Admin, Teacher, User, TeacherApplication
from app.utils.auth_util import admin_session_version, teacher_session_version
from test_engineering import TestConfig


class CertificationTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        self.client = self.app.test_client()
        db.session.add_all([Admin(username="reviewer", password="unused"),
                            Teacher(job_no="T1234",name="既有老师",password=generate_password_hash("test-password")),
                            User(nickname="测试的用户", password="unused")])
        db.session.commit()
        self.payload = dict(name="申请老师",email="teacher@example.com",institution="测试大学",
                            qualification="心理咨询师",resume="心理咨询工作经历")
        self.admin = {"Authorization":"Bearer "+create_access_token(identity="admin:1",
                      additional_claims={"version":admin_session_version(db.session.get(Admin,1))})}
        self.teacher = {"Authorization":"Bearer "+create_access_token(identity="teacher:1",
                        additional_claims={"version":teacher_session_version(db.session.get(Teacher,1))})}
        self.url = "/api/auth/teacher-applications"
        self.manage = "/api/admin/manage/teacher-applications"

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def submit(self):
        self.assertEqual(self.client.post(self.url,json=self.payload).status_code,201)
        return TeacherApplication.query.one().id

    def test_validation_and_permissions(self):
        self.assertEqual(self.client.post(self.url,json={}).status_code,400)
        self.assertEqual(self.client.post(self.url,json={**self.payload,"email":"bad"}).status_code,400)
        key = self.submit()
        self.assertEqual(self.client.post(self.url,json=self.payload).status_code,409)
        self.assertEqual(Teacher.query.count(),1)
        self.assertEqual(self.client.get(self.manage).status_code,401)
        self.assertEqual(self.client.get(self.manage,headers=self.teacher).status_code,403)
        self.assertEqual(self.client.put(f"{self.manage}/{key}",headers=self.teacher,json={"action":"approve"}).status_code,403)
        self.assertEqual(self.client.get(self.manage,headers=self.admin).json["data"]["pending"],1)

    @patch("app.api.teacher_application.send_notice")
    def test_approval_and_mail_retry(self,send):
        key=self.submit()
        send.side_effect=OSError("offline")
        r=self.client.put(f"{self.manage}/{key}",headers=self.admin,json={"action":"approve"})
        self.assertEqual(r.status_code,200)
        data=r.json["data"]
        self.assertEqual(data["status"],"approved")
        self.assertEqual(data["mail_status"],"failed")
        self.assertRegex(data["job_no"],r"^T[0-9]{4}$")
        self.assertNotEqual(data["job_no"],"T1234")
        self.assertTrue(check_password_hash(Teacher.query.filter_by(job_no=data["job_no"]).one().password,"123456"))
        self.assertEqual(self.client.put(f"{self.manage}/{key}",headers=self.admin,json={"action":"approve"}).status_code,409)
        login=self.client.post("/api/auth/login",json=dict(role="teacher",account=data["job_no"],password="123456"))
        self.assertEqual(login.status_code,200)
        send.side_effect=None
        self.assertEqual(self.client.put(f"{self.manage}/{key}",headers=self.admin,json={"action":"retry"}).json["data"]["mail_status"],"sent")
        self.client.put(f"{self.manage}/{key}",headers=self.admin,json={"action":"retry"})
        self.assertEqual(send.call_count,2)
        self.assertEqual(Teacher.query.count(),2)

    @patch("app.api.teacher_application.send_notice")
    def test_rejection_reapply(self,send):
        key=self.submit()
        r=self.client.put(f"{self.manage}/{key}",headers=self.admin,json={"action":"reject","remark":"请补充材料"})
        self.assertEqual(r.json["data"]["status"],"rejected")
        self.assertEqual(r.json["data"]["mail_status"],"sent")
        self.assertEqual(Teacher.query.count(),1)
        self.assertEqual(self.client.post(self.url,json=self.payload).status_code,201)

    def test_mail_content(self):
        from app.services.certification_mail import notice_message
        self.app.config["SMTP_USER"]="sender@example.com"
        row=TeacherApplication(name="test",email="teacher@example.com",status="approved")
        msg=notice_message(row,"T9876")
        self.assertEqual(msg["Subject"],"[Empathia]心理辅导老师认证通过")
        self.assertIn("T9876",msg.get_body(("plain",)).get_content())
        self.assertIn("123456",msg.get_body(("html",)).get_content())
        self.assertIn("color:#c52f31",msg.get_body(("html",)).get_content())

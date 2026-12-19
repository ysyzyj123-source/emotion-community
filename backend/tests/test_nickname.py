"""Validate shared name rules through actual HTTP endpoints in isolated SQLite."""
import unittest
from flask_jwt_extended import create_access_token
from sqlalchemy import BigInteger
from sqlalchemy.ext.compiler import compiles
from werkzeug.security import generate_password_hash
from app import create_app, db
from app.models import User, Teacher, Admin
from app.services.nickname import valid_nickname
from app.services.community import scoped_alias
from config import Config


@compiles(BigInteger, "sqlite")
def sqlite_bigint(type_, compiler, **kw):
    return "INTEGER"


class TestConfig(Config):
    TESTING = True
    AUTO_CREATE_TABLES = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    JWT_SECRET_KEY = "nickname-tests-isolated-not-production"


class NicknameTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.ctx.pop()

    def test_format(self):
        for name in ("微光的云朵", "12的34", "A的abcdef", "微光的12", "AB的云朵", "01的ABC", "的的的的的"):
            self.assertTrue(valid_nickname(name), name)
        for name in ("云的云朵", "森林谷的微光", "1的12", "123的AB", "A1的云朵", "微A的AB",
                     "abcdefg的AB", "的AB", "AA的", "AA的AB\n", " AA的AB", "AA的A B", "（AA）的（AB）", "", None):
            self.assertFalse(valid_nickname(name), name)

    def test_register_login_rename(self):
        password = "demo-password"
        name = "微光的12"
        r = self.client.post("/api/auth/register", json={"nickname": name, "password": password})
        self.assertEqual(r.status_code, 201)
        uid = r.json["data"]["user_id"]
        for invalid in ("云的云朵", "123的AB", "A1的云朵"):
            self.assertEqual(self.client.post("/api/auth/register", json={"nickname":invalid,"password":password}).status_code,400)
            self.assertEqual(self.client.post("/api/auth/login",json={"account":invalid,"password":password,"role":"student"}).status_code,400)
        r = self.client.post("/api/auth/login",json={"account":name,"password":password,"role":"student"})
        self.assertEqual(r.json["code"], 0)
        headers = {"Authorization": "Bearer "+r.json["data"]["token"]}
        self.assertEqual(self.client.put("/api/user/profile",json={"nickname":"A1的云朵"},headers=headers).status_code,400)
        self.assertEqual(self.client.put("/api/user/profile",json={"nickname":"ABCdef的00"},headers=headers).status_code,200)
        self.assertEqual(db.session.get(User,uid).nickname,"ABCdef的00")
        self.assertEqual(self.client.post("/api/auth/login",json={"account":"ABCdef的00","password":password,"role":"student"}).json["code"],0)

    def test_staff_and_anonymity(self):
        db.session.add_all([Teacher(job_no="T001",name="测试老师",password=generate_password_hash("demo-password")),
                            Admin(username="testadmin",password=generate_password_hash("demo-password"))])
        db.session.commit()
        for role, name in (("teacher","T001"),("admin","testadmin")):
            self.assertEqual(self.client.post("/api/auth/login",json={"role":role,"account":name,"password":"demo-password"}).json["code"],0)
        for name in (scoped_alias("support",1,1), scoped_alias("booking",1,1)):
            self.assertTrue(valid_nickname(name),name)
        self.assertNotEqual(scoped_alias("support",1,1), scoped_alias("booking",1,1))

    def test_reserved_admin_in_student_login(self):
        name = "系统的管理"
        password = "test-admin-password"
        db.session.add(Admin(username=name, password=generate_password_hash(password)))
        db.session.commit()
        login = lambda pw: self.client.post("/api/auth/login", json={"role":"student","account":name,"password":pw})
        self.assertEqual(login("wrong").status_code, 400)
        response = login(password)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["data"]["role"], "admin")
        self.assertEqual(self.client.post("/api/auth/register", json={"nickname":name,"password":password}).status_code, 409)
        student = self.client.post("/api/auth/register", json={"nickname":"微光的云朵","password":password})
        self.assertEqual(student.status_code, 201)
        token = self.client.post("/api/auth/login", json={"account":"微光的云朵","password":password,"role":"student"}).json["data"]
        self.assertEqual(token["role"], "student")
        self.assertEqual(self.client.put("/api/user/profile", json={"nickname":name}, headers={"Authorization":"Bearer "+token["token"]}).status_code, 409)

    def test_admin_password_change(self):
        name, old, new = "系统的管理", "test-admin-old", "test-admin-new"
        db.session.add(Admin(username=name, password=generate_password_hash(old)))
        db.session.add(User(nickname="微光的云朵", password=generate_password_hash(old)))
        db.session.commit()
        login = lambda account, pw: self.client.post("/api/auth/login", json={"role":"student","account":account,"password":pw})
        headers = lambda response: {"Authorization":"Bearer "+response.json["data"]["token"]}
        admin = headers(login(name,old))
        other_session = headers(login(name,old))
        student = headers(login("微光的云朵",old))
        path = "/api/admin/password"
        self.assertEqual(self.client.put(path, headers=student, json={"old":old,"new":new}).status_code,403)
        self.assertEqual(self.client.put(path, headers=admin, json={"old":"wrong","new":new}).status_code,400)
        self.assertEqual(self.client.put(path, headers=admin, json={"old":old,"new":old}).status_code,400)
        self.assertEqual(self.client.put(path, headers=admin, json={"old":old,"new":new}).status_code,200)
        for session in (admin, other_session):
            self.assertEqual(self.client.get("/api/admin/users", headers=session).status_code,401)
        self.assertEqual(login(name,old).status_code,400)
        self.assertEqual(self.client.get("/api/admin/users",headers=headers(login(name,new))).status_code,200)
        self.assertEqual(self.client.get("/api/user/profile",headers=student).status_code,200)

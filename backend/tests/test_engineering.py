"""隔离 SQLite 回归；不启动模型、不调用外部 API、不访问业务数据库。"""
import unittest
from unittest.mock import patch, Mock
from sqlalchemy import BigInteger
from sqlalchemy.ext.compiler import compiles
from flask_jwt_extended import create_access_token

from app import create_app, db
from app.models import User, Category, Post, SentimentResult, WarningRecord, PostSentimentState
from config import Config
from app.services.ml_service import reindex_search_async
from manage_db import schema_sql, upgrade_plan
from sqlalchemy.dialects import mysql


@compiles(BigInteger, "sqlite")
def sqlite_bigint(type_, compiler, **kw):
    return "INTEGER"


class TestConfig(Config):
    TESTING = True
    AUTO_CREATE_TABLES = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    JWT_SECRET_KEY = "isolated-test-key-that-is-at-least-32-bytes"


class EngineeringTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        self.client = self.app.test_client()
        db.session.add_all([User(nickname="测试", password="unused"), Category(name="生活")])
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.ctx.pop()

    def headers(self, role):
        return {"Authorization": "Bearer " + create_access_token(identity=f"{role}:1")}

    def test_post_warning_valence_and_refresh(self):
        analysis = {"sentiment": "负向", "valence": -6.0, "emergency": "关注", "score": .6}
        fused = dict(analysis, final_sentiment="负向", final_valence=-.6)
        with patch("app.api.post.analyze_sentiment", return_value=analysis), \
             patch("app.api.post.analyze_topic", return_value={"category": "生活"}), \
             patch("app.services.sentiment_fusion.sentiment_fusion", return_value=fused), \
             patch("app.services.risk_recheck.apply_risk_recheck", side_effect=lambda t, s: s), \
             patch("threading.Thread") as thread:
            response = self.client.post("/api/post", json={"title": "测试", "content": "测试正文"},
                                        headers=self.headers("student"))
        self.assertEqual(response.status_code, 201, response.json)
        self.assertEqual(WarningRecord.query.one().status, "pending")
        self.assertAlmostEqual(Post.query.one().emotion_value, -6)
        self.assertAlmostEqual(SentimentResult.query.one().valence, -6)
        self.assertAlmostEqual(PostSentimentState.query.one().initial_valence, -.6)
        self.assertAlmostEqual(PostSentimentState.query.one().current_valence, -.6)
        self.assertEqual(thread.call_args.kwargs["args"], (TestConfig.ML_SEARCH_REINDEX_URL,))
        stats = self.client.get("/api/warning/stats", headers=self.headers("teacher"))
        self.assertEqual(stats.json["data"]["pending"], 1)

    def test_reply_warning_is_independent(self):
        post = Post(user_id=1, category_id=1, title="普通帖子", content="今天去跑步", status=1, emotion_value=3)
        db.session.add(post)
        db.session.commit()
        result = {"sentiment": "负向", "emergency": "紧急", "valence": -9, "score": .9}
        with patch("app.api.reply.analyze_reply", return_value={"label": "中性"}), \
             patch("app.api.reply.analyze_sentiment", return_value=result):
            res = self.client.post(f"/api/reply/{post.id}", json={"content":"测试回复"}, headers=self.headers("student"))
        self.assertEqual(res.status_code, 201, res.data)
        w = WarningRecord.query.one()
        self.assertEqual(post.emotion_value, 3)
        self.assertTrue(w.reply_id)
        self.assertEqual(SentimentResult.query.one().sentiment, "负向")
        detail = self.client.get(f"/api/warning/{w.id}", headers=self.headers("teacher")).get_json()["data"]
        self.assertEqual(detail["source_content"], "测试回复")
        self.assertEqual(detail["risk"]["emergency_level"], 2)
        self.assertEqual(self.client.get("/api/warning/list", headers=self.headers("teacher")).get_json()["data"]["items"][0]["content"], "测试回复")

    def test_review_and_history(self):
        from app.models import Teacher
        db.session.add(Teacher(job_no="T01",name="测试老师",password="unused"))
        db.session.commit()
        student, teacher = self.headers("student"), self.headers("teacher")
        ai = dict(sentiment="负向",emergency="正常",valence=-4,score=.4)
        text = "连续几天睡不着，白天学不进去"
        with patch("app.api.post.analyze_sentiment",return_value=ai), \
             patch("app.api.post.analyze_topic",return_value={"category":"生活"}), \
             patch("app.services.sentiment_fusion.sentiment_fusion",return_value=ai), \
             patch("app.services.risk_recheck.deepseek_risk_recheck",return_value=None), \
             patch("threading.Thread"):
            res=self.client.post("/api/post",json={"title":"近况","content":text},headers=student)
        self.assertEqual(res.status_code,201,res.data)
        self.assertFalse(res.json["data"]["warning"])
        w=WarningRecord.query.one()
        self.assertTrue(w.review_reason)
        path=f"/api/warning/{w.id}"
        self.assertEqual(self.client.get(path,headers=student).status_code,403)
        self.assertFalse(self.client.get(f"/api/post/{w.post_id}",headers=student).json["data"]["is_warning"])
        def update(**data):
            return self.client.put(path+"/status",json=data,headers=teacher)
        self.assertEqual(update(status="resolved").status_code,400)
        self.assertEqual(update(status="following",handle_remark="首次跟进").status_code,200)
        self.assertEqual(update(status="resolved",review_outcome="关注",handle_remark="核实完成").status_code,200)
        data=self.client.get(path,headers=teacher).json["data"]
        self.assertEqual(data["review_outcome"],"关注")
        self.assertEqual(data["risk"]["emergency"],"正常")
        self.assertEqual([e["remark"] for e in data["history"]],["核实完成","首次跟进"])
        self.assertEqual(self.client.get("/api/warning/list?status=review",headers=teacher).json["data"]["items"],[])
        with patch("app.api.reply.analyze_reply",return_value=None), \
             patch("app.api.reply.analyze_sentiment",return_value=ai), \
             patch("app.services.risk_recheck.deepseek_risk_recheck",return_value=None):
            res=self.client.post(f"/api/reply/{w.post_id}",json={"content":text},headers=student)
        self.assertEqual(res.status_code,201,res.data)
        item=self.client.get("/api/warning/list?status=review",headers=teacher).json["data"]["items"][0]
        self.assertTrue(item["reply_id"])
        self.assertTrue(item["review_reason"])

    def test_search_visibility_and_fallback(self):
        for i in range(4):
            db.session.add(Post(user_id=1, category_id=1, title=f"图书馆{i}",content="阅览室",status=int(i!=0)))
        db.session.commit()
        def search(suffix):
            return self.client.get("/api/search/posts?q=图书馆"+suffix,headers=self.headers("student")).json["data"]
        hits = [{"post_id":i} for i in (1,4,2,4,3)]
        with patch("app.api.search.ml_search",return_value=(hits,len(hits))):
            data=search("&page_size=2")
            self.assertEqual(data["total"],3)
            self.assertEqual([r["post_id"] for r in data["items"]],[4,2])
            self.assertEqual(search("&page_size=2&page=2")["items"][0]["post_id"],3)
            self.assertEqual(search("&category_id=2")["total"],0)
        with patch("app.api.search.ml_search",return_value=([],0)):
            data=search("")
            self.assertEqual(data["mode"],"keyword")
            self.assertEqual(data["total"],3)
            self.assertEqual(search("%25")["total"],0)

    def test_community_interactions(self):
        from app.models import Reply, Collect, PointRecord
        from app.models.incentive import Inbox
        db.session.add_all([User(nickname="同学乙",password="unused"),User(nickname="同学丙",password="unused"),
                            Post(user_id=1,category_id=1,title="讨论",content="问题",status=1)])
        db.session.commit()
        def login(i):
            return {"Authorization":"Bearer "+create_access_token(identity=f"student:{i}")}
        owner,guest,other = map(login,(1,2,3))
        def reply(headers,parent=None):
            data={"content":"希望能帮到你","parent_id":parent}
            with patch("app.api.reply.analyze_reply",return_value={"label":"友善"}), \
                 patch("app.api.reply.analyze_sentiment",return_value=dict(sentiment="正向",valence=6,emergency="正常")):
                res=self.client.post("/api/reply/1",json=data,headers=headers)
            self.assertEqual(res.status_code,201,res.data)
            return res.json["data"]
        a = reply(guest)["reply_id"]
        b = reply(other,a)["reply_id"]
        c = reply(owner,b)["reply_id"]
        like=f"/api/reply/{a}/like"
        adopt=f"/api/reply/{a}/adopt"
        self.assertEqual(self.client.put(like,headers=guest).status_code,403)
        self.assertEqual(self.client.put(adopt,headers=other).status_code,403)
        for method, count in [("put",1),("put",1),("delete",0),("delete",0),("put",1)]:
            res=getattr(self.client,method)(like,headers=owner)
            self.assertEqual(res.json["data"]["like_count"],count)
        for _ in range(2):
            self.assertEqual(self.client.put(adopt,headers=owner).status_code,200)
        self.assertEqual(self.client.put(f"/api/reply/{b}/adopt",headers=owner).status_code,409)
        self.assertEqual(self.client.put(f"/api/reply/{c}/adopt",headers=owner).status_code,403)
        listing=self.client.get("/api/reply/post/1",headers=owner).json["data"]["items"]
        self.assertEqual(len(listing[0]["children"]),2)
        self.assertTrue(listing[0]["liked"])
        self.assertTrue(listing[0]["adopted"])
        self.assertFalse(listing[0]["children"][0]["can_adopt"])
        self.assertEqual(db.session.get(User,2).points,13)
        self.assertEqual(PointRecord.query.filter_by(action="reply_liked").count(),1)
        self.assertEqual(PointRecord.query.filter_by(action="adopted").count(),1)
        for _ in range(2):
            self.client.put("/api/user/collect/1",headers=guest)
        self.assertEqual(Collect.query.count(),1)
        self.assertTrue(self.client.get("/api/post/1",headers=guest).json["data"]["collected"])
        for kind,total in (("posts",0),("replies",1),("collections",1),("messages",3)):
            data=self.client.get("/api/user/activity/"+kind,headers=guest).json["data"]
            self.assertEqual(data["total"],total)
        notice=Inbox.query.filter_by(user_id=2).first()
        for who,changed in ((owner,0),(guest,1),(guest,0)):
            res=self.client.put("/api/user/messages/read",headers=who,json={"id":notice.id})
            self.assertEqual(res.json["data"]["changed"],changed)
        self.assertEqual(self.client.get("/api/user/unread",headers=guest).json["data"]["count"],2)
        self.client.put("/api/user/messages/read",headers=guest,json={"all":True})
        self.assertEqual(self.client.get("/api/user/unread",headers=guest).json["data"]["count"],0)
        self.client.delete("/api/user/collect/1",headers=guest)
        self.assertEqual(Collect.query.count(),0)
        self.assertEqual(self.client.put("/api/user/profile",json={"nickname":"同学丙"},headers=guest).status_code,409)
        self.assertEqual(self.client.put("/api/user/profile",json={"nickname":"新昵称"},headers=guest).status_code,200)
        self.assertEqual(self.client.delete(f"/api/reply/{a}",headers=guest).status_code,200)
        self.assertEqual(Reply.query.count(),0)
        repeated = reply(guest)
        self.assertEqual(repeated["reply_points"],0)
        self.assertEqual(repeated["author_points"],0)
        self.client.put("/api/reply/%d/adopt" % repeated["reply_id"],headers=owner)
        self.assertEqual(PointRecord.query.filter_by(action="adopted").count(),1)
        self.assertEqual(db.session.get(User,2).points,13)

    def test_discussion_decay(self):
        from app.services.dynamic_sentiment import discussion
        from datetime import datetime, timedelta
        from types import SimpleNamespace
        now = datetime(2026, 1, 1)
        c = SimpleNamespace(user_id=2, parent_id=None, id=1, like_count=0, ai_valence=.8, create_time=now)
        self.assertEqual(discussion(-.8, [], 1, now)[1], -.8)
        one = discussion(-.8, [c], 1, now)[1]
        self.assertLess(one, discussion(-.8, [c]*10, 1, now)[1])
        self.assertLess(discussion(-.8, [c], 1, now+timedelta(days=3))[1], one)

    def test_admin_endpoints_require_role(self):
        for path in ("users", "posts/audit", "config/points", "stats/board"):
            url = "/api/admin/" + path
            self.assertEqual(self.client.get(url).status_code, 401)
            self.assertEqual(self.client.get(url, headers=self.headers("student")).status_code, 403)
            self.assertEqual(self.client.get(url, headers=self.headers("teacher")).status_code, 403)
            self.assertEqual(self.client.get(url, headers=self.headers("admin")).status_code, 200)

    def test_admin_can_manage_user_and_post(self):
        headers = self.headers("admin")
        user_response = self.client.put("/api/admin/users/1/status", json={"status": 0}, headers=headers)
        self.assertEqual(user_response.status_code, 200)
        self.assertEqual(db.session.get(User, 1).status, 0)

        post = Post(category_id=1, user_id=1, title="待审核", content="内容", status=1)
        db.session.add(post)
        db.session.commit()
        with patch("app.api.admin.threading.Thread") as thread:
            post_response = self.client.put(f"/api/admin/posts/{post.id}/status",
                                            json={"status": 0}, headers=headers)
        self.assertEqual(post_response.status_code, 200)
        self.assertEqual(db.session.get(Post, post.id).status, 0)
        thread.assert_called_once()
        stats = self.client.get("/api/admin/stats/board", headers=headers).json["data"]
        self.assertEqual(stats["users"]["disabled"], 1)
        self.assertEqual(stats["posts"]["hidden"], 1)

    def test_current_schema_contains_new_tables(self):
        for name in ("reply_like","inbox","reward_claim"):
            self.assertIn("CREATE TABLE IF NOT EXISTS "+name+" (",schema_sql())
        sql = schema_sql()
        for name in ("risk_recheck_record", "model_feedback", "post_sentiment_state"):
            self.assertIn("CREATE TABLE IF NOT EXISTS " + name, sql)
        self.assertIn("handled_by", sql)
        self.assertIn("status VARCHAR(20)", sql)

    def test_change_password_and_login(self):
        from werkzeug.security import generate_password_hash
        user = User.query.one()
        user.password = generate_password_hash("before123")
        db.session.commit()
        headers = self.headers("student")
        for old,code in (("wrong",400),("before123",200)):
            result = self.client.put("/api/user/password",headers=headers,
                                     json=dict(old=old,new="after123"))
            self.assertEqual(result.status_code,code)
        self.assertEqual(self.client.get("/api/user/profile",headers=headers).status_code,401)
        res = self.client.post("/api/auth/login",json=dict(role="student",account="测试",password="after123"))
        new_headers = {"Authorization":"Bearer "+res.json["data"]["token"]}
        self.assertEqual(self.client.get("/api/user/profile",headers=new_headers).status_code,200)

    def test_trend_includes_reply_analysis(self):
        from datetime import datetime
        db.session.add_all([SentimentResult(target_type="post",target_id=1,emergency="正常"),
                            SentimentResult(target_type="reply",target_id=2,emergency="紧急"),
                            WarningRecord(post_id=1,reply_id=2,handled_at=datetime.utcnow())])
        db.session.commit()
        def trend(kind):
            return self.client.get("/api/warning/trend/"+kind,headers=self.headers("teacher")).json["data"]
        summary = trend("summary")
        self.assertEqual((summary["posts"],summary["replies"],summary["reviewed"]),(1,1,1))
        self.assertEqual(summary["high_risk_rate"],.5)
        self.assertEqual(trend("risk")["items"][0]["urgent"],1)

    def test_cache_failure_and_category_guard(self):
        from redis.exceptions import RedisError
        from app.services.community import categories
        with (patch.dict(self.app.config, TESTING=False),
              patch.object(self.app.redis,"get",side_effect=RedisError),
              patch.object(self.app.redis,"setex",side_effect=RedisError)):
            self.assertEqual(categories()[0]["name"],"生活")
        path = "/api/admin/manage/categories/1"
        self.assertEqual(self.client.put(path,headers=self.headers("admin"),json={"status":0}).status_code,400)
        self.assertEqual(self.client.put(path,headers=self.headers("admin"),json={"status":1,"sort":5}).status_code,200)
        self.assertEqual(Category.query.one().sort,5)

    def test_report_visibility_and_waiting(self):
        from app.models import Reply, AdminLog
        db.session.add_all([User(id=2,nickname="秘密账号",password="unused"),
                            Post(id=1,user_id=1,category_id=1,title="话题",content="原文"),
                            Reply(id=1,user_id=2,post_id=1,content="回复内容")])
        db.session.commit()
        student, admin = self.headers("student"), self.headers("admin")
        def get(path):
            return self.client.get("/api/"+path,headers=student).json["data"]
        self.assertNotEqual(get("reply/post/1")["items"][0]["author_nickname"],"秘密账号")
        self.assertEqual(get("post/list?waiting=1")["total"],0)
        body = dict(target_type="reply",target_id=1,reason="测试举报")
        for code in (200,409):
            self.assertEqual(self.client.post("/api/user/reports",json=body,headers=student).status_code,code)
        path = "/api/admin/manage/reports"
        self.assertEqual(self.client.get(path,headers=student).status_code,403)
        self.assertEqual(self.client.get(path,headers=admin).json["data"]["items"][0]["evidence"],"回复内容")
        for code in (200,409):
            self.assertEqual(self.client.put(path+"/1",headers=admin,json={"decision":"hide"}).status_code,code)
        self.assertEqual(get("reply/post/1")["items"],[])
        self.assertEqual(get("post/list?waiting=1")["total"],1)
        self.assertEqual(self.client.put("/api/admin/manage/replies/1",headers=admin,json={"status":1}).status_code,200)
        self.assertEqual(get("post/list")["items"][0]["supporters"],1)
        self.assertEqual(AdminLog.query.count(),3)

    def test_reactivation_keeps_old_token_revoked(self):
        student = self.headers("student")
        for state in (0,1):
            self.client.put("/api/admin/users/1/status",headers=self.headers("admin"),json={"status":state})
            self.assertEqual(self.client.get("/api/user/profile",headers=student).status_code,401)

    def test_rule_change(self):
        from app.services.point_service import add_points
        path = "/api/admin/manage/points/post"
        for points,code in ((-1,400),(9,200),(0,200)):
            self.assertEqual(self.client.put(path,headers=self.headers("admin"),json={"points":points}).status_code,code)
            if code==200:
                self.assertEqual(add_points(1,"post"),points)

    def test_withdraw_and_anonymity(self):
        from app.services.community import alias
        self.assertNotEqual(alias(1,1),alias(2,1))
        db.session.add(Post(id=1,user_id=1,category_id=1,title="标题",content="原文"))
        db.session.commit()
        student = self.headers("student")
        path = "/api/post/1"
        self.assertEqual(self.client.get(path,headers=student).json["data"]["author_nickname"],alias(1,1))
        with patch("threading.Thread"):
            self.assertEqual(self.client.delete(path,headers=student).status_code,200)
        self.assertEqual(self.client.get(path,headers=student).status_code,404)
        self.assertEqual(self.client.put("/api/admin/posts/1/status",headers=self.headers("admin"),json={"status":1}).status_code,409)



class RefreshTests(unittest.TestCase):
    def test_refresh_without_flask_context(self):
        with patch("app.services.ml_service.requests.post") as post:
            post.return_value = Mock()
            reindex_search_async("http://test.invalid/index/reindex")
            post.assert_called_once_with("http://test.invalid/index/reindex", timeout=10)
            post.return_value.raise_for_status.assert_called_once()

    def test_missing_url_skips_request(self):
        with patch("app.services.ml_service.requests.post") as post:
            reindex_search_async(None)
            post.assert_not_called()


class MigrationTests(unittest.TestCase):
    def test_empty_database_plan_has_all_tables(self):
        inspector = Mock()
        inspector.get_table_names.return_value = []
        connection = Mock(dialect=mysql.dialect())
        with patch("manage_db.inspect", return_value=inspector):
            statements = upgrade_plan(connection)
        self.assertEqual(len(statements), len(db.metadata.tables))
        self.assertTrue(all(s.lstrip().startswith("CREATE TABLE") for s in statements))
        connection.execute.assert_not_called()

    def test_legacy_warning_columns_preserved(self):
        inspector = Mock()
        inspector.get_table_names.return_value = ["warning"]
        inspector.get_columns.return_value = [
            {"name": name, "type": mysql.INTEGER(), "nullable": True}
            for name in ("id", "post_id", "emergency", "status", "handler", "handle_time", "handle_note", "create_time")
        ]
        connection = Mock(dialect=mysql.dialect())
        with patch("manage_db.inspect", return_value=inspector):
            statements = upgrade_plan(connection)
        sql = "\n".join(statements)
        self.assertIn("CHANGE COLUMN `handler` handled_by", sql)
        self.assertIn("CHANGE COLUMN `handle_time` handled_at", sql)
        self.assertIn("MODIFY COLUMN `status` VARCHAR(20)", sql)
        self.assertIn("WHEN '0' THEN 'pending'", sql)
        self.assertNotIn("DROP", sql)
        self.assertIn("reply_id", sql)
        self.assertIn("ADD COLUMN review_reason", sql)
        self.assertIn("ADD COLUMN review_outcome", sql)
        self.assertIn("CREATE TABLE warning_event", sql)
        connection.execute.assert_not_called()


class ConfigurationTests(unittest.TestCase):
    def test_production_rejects_ephemeral_secret_and_root_password(self):
        class UnsafeConfig(TestConfig):
            TESTING = False
            DEBUG = False
            SECRET_KEY_IS_EPHEMERAL = True
            MYSQL_PASSWORD = "root"

        with self.assertRaisesRegex(RuntimeError, "SECRET_KEY, MYSQL_PASSWORD"):
            create_app(UnsafeConfig)


if __name__ == "__main__":
    unittest.main()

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
        sql = schema_sql()
        for name in ("risk_recheck_record", "model_feedback", "post_sentiment_state"):
            self.assertIn("CREATE TABLE IF NOT EXISTS " + name, sql)
        self.assertIn("handled_by", sql)
        self.assertIn("status VARCHAR(20)", sql)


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

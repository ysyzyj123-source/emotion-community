"""隔离 SQLite 回归；不启动模型、不调用外部 API、不访问业务数据库。"""
import unittest
from unittest.mock import patch, Mock
from sqlalchemy import BigInteger
from sqlalchemy.ext.compiler import compiles
from flask_jwt_extended import create_access_token

from app import create_app, db
from app.models import Admin, User, Category, Post, SentimentResult, WarningRecord, PostSentimentState, Teacher
from app.utils.auth_util import admin_session_version, teacher_session_version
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
    def test_model_history_permissions(self):
        for route in ('feedback','integrity'):
            for role in ('student','teacher'):
                self.assertEqual(self.client.get('/api/admin/models/'+route,headers=self.headers(role)).status_code,403)
        from app.models.analysis import ModelFeedback
        db.session.add(ModelFeedback(post_id=1,remark='private',pred_emergency='关注',actual_emergency='正常'))
        db.session.commit()
        result=self.client.get('/api/admin/models/feedback',headers=self.headers('admin')).json['data']
        self.assertEqual(result['items'][0]['actual_emergency'],'正常')
        self.assertNotIn('remark',result['items'][0])

    def test_model_center_admin_only(self):
        url = '/api/admin/manage/models'
        for role in ('teacher','student'):
            self.assertEqual(self.client.get(url,headers=self.headers(role)).status_code,403)
        with patch('requests.Session.get',return_value=Mock(status_code=200,
                   json=lambda:dict(version='local',samples=8,mean_ms=25,rss_mb=412,text='private'))):
            response = self.client.get(url,headers=self.headers('admin'))
            self.assertEqual(response.status_code,200)
            data = response.json['data']
            self.assertEqual(len(data['services']),4)
            self.assertTrue(data['services'][0]['online'])
            self.assertNotIn('text',data['services'][0])
            self.assertEqual(set(data['evaluation']),{'risk','reply'})

    def setUp(self):
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        self.client = self.app.test_client()
        db.session.add_all([Admin(username="testadmin", password="unused"), User(nickname="测试的用户", password="unused"), Category(name="生活"), Teacher(job_no="T01",name="测试老师",password="unused")])
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.ctx.pop()

    def headers(self, role):
        claims = {"version": admin_session_version(db.session.get(Admin, 1))} if role == "admin" else {"version": teacher_session_version(db.session.get(Teacher, 1))} if role == "teacher" else {}
        return {"Authorization": "Bearer " + create_access_token(identity=f"{role}:1", additional_claims=claims)}

    def test_dashboard_trend_recent_public_posts_and_score_units(self):
        from datetime import datetime, timedelta
        start = datetime(2026, 1, 1)
        for i, (score, status) in enumerate([(-3, 1), (6, 1), (-8, 1), (9, 0)]):
            p = Post(user_id=1, category_id=1, title=f'测试{i}', content='正文',
                     emotion_value=score, status=status, create_time=start+timedelta(days=i))
            db.session.add(p)
            db.session.flush()
            db.session.add(SentimentResult(target_id=p.id, target_type='post', valence=score/10))
        db.session.commit()
        path = '/api/dashboard/sentiment-trend?limit=2'
        self.assertEqual(self.client.get(path, headers=self.headers('student')).status_code, 403)
        data = self.client.get(path, headers=self.headers('admin')).json['data']
        self.assertEqual([p['valence'] for p in data['points']], [6,-8])
        self.assertEqual(data['avg'], -1)

    def test_admin_reply_list_uses_author_and_post_title(self):
        from app.models import Reply
        post = Post(user_id=1, category_id=1, title="测试帖子", content="正文")
        db.session.add(post)
        db.session.flush()
        db.session.add(Reply(user_id=1, post_id=post.id, content="测试评论", hidden=False))
        db.session.commit()
        path = "/api/admin/manage/replies"
        self.assertEqual(self.client.get(path, headers=self.headers("student")).status_code, 403)
        response = self.client.get(path+"?keyword=测试评论&status=1", headers=self.headers("admin"))
        self.assertEqual(response.status_code, 200)
        item = response.json["data"]["items"][0]
        self.assertEqual(item["author"], "测试的用户")
        self.assertEqual(item["post_title"], "测试帖子")
        self.assertEqual(item["content"], "测试评论")
        self.assertEqual(item["status"], 1)
        self.assertTrue(item["create_time"])
        self.assertIsInstance(item["id"], int)

    def test_admin_review_post_attachments(self):
        from io import BytesIO
        from PIL import Image
        from app.models.media import CommunityMedia
        from app.models import Reply

        picture = BytesIO()
        Image.new('RGB', (20, 20), 'green').save(picture, 'JPEG')
        post = Post(user_id=1, category_id=1, title='审查详情', content='完整正文', status=1)
        other = Post(user_id=1, category_id=1, title='另一帖子', content='其他内容', status=1)
        db.session.add_all([post, other])
        db.session.flush()
        reply = Reply(user_id=1, post_id=post.id, content='评论')
        db.session.add(reply)
        db.session.flush()
        nested = Reply(user_id=1, post_id=post.id, parent_id=reply.id, content='审查评论关键词', hidden=True)
        db.session.add_all([nested, Reply(user_id=1, post_id=other.id, content='其他帖评论')])
        db.session.flush()
        db.session.add_all([
            CommunityMedia(id='review-image', post_id=post.id, kind='image', status='approved', mime='image/jpeg', payload=picture.getvalue(), position=0),
            CommunityMedia(id='review-audio', post_id=post.id, kind='audio', status='approved', mime='audio/wav', payload=b'RIFFtest', position=1),
            CommunityMedia(id='review-missing', post_id=post.id, kind='image', status='unavailable', position=2),
            CommunityMedia(id='review-reply', post_id=post.id, reply_id=reply.id, kind='image', status='approved', mime='image/jpeg', payload=picture.getvalue(), position=0),
            CommunityMedia(id='review-other', post_id=other.id, kind='image', status='approved', mime='image/jpeg', payload=picture.getvalue(), position=0),
        ])
        db.session.commit()
        admin, student, teacher = (self.headers(role) for role in ('admin', 'student', 'teacher'))
        path = f'/api/admin/posts/{post.id}'
        listed = self.client.get('/api/admin/posts/audit', headers=admin).json['data']['items']
        row = next(item for item in listed if item['id'] == post.id)
        self.assertEqual((row['image_count'], row['audio_count']), (2, 1))
        self.assertEqual(row['reply_count'], 2)
        found = self.client.get('/api/admin/posts/audit?keyword=审查评论关键词', headers=admin).json['data']['items']
        self.assertEqual([item['id'] for item in found], [post.id])
        for status in (1, 0):
            post.status = status
            db.session.commit()
            detail = self.client.get(path, headers=admin).json['data']
            self.assertEqual(detail['content'], '完整正文')
            self.assertEqual(detail['status'], status)
            self.assertEqual([item['id'] for item in detail['media']], ['review-image', 'review-audio', 'review-missing'])
            response = self.client.get(path+'/media/review-image', headers=admin)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.mimetype, 'image/jpeg')
            self.assertEqual(response.data, picture.getvalue())
            self.assertEqual(response.headers['Cache-Control'], 'private, no-store')
            self.assertEqual(self.client.get(path+'/media/review-audio', headers=admin).mimetype, 'audio/wav')
            self.assertEqual(self.client.get(path+'/media/review-reply', headers=admin).status_code, 200)
            thread = self.client.get(path+'/replies', headers=admin).json['data']['items']
            self.assertEqual([r['reply_id'] for r in thread], [reply.id, nested.id])
            self.assertEqual(thread[0]['media'][0]['id'], 'review-reply')
            self.assertEqual(thread[1]['parent_id'], reply.id)
            self.assertTrue(thread[1]['hidden'])
            for key in ('review-missing', 'review-other'):
                self.assertEqual(self.client.get(path+'/media/'+key, headers=admin).status_code, 404)
            for headers in (student, teacher, {}):
                expected = 403 if headers else 401
                self.assertEqual(self.client.get(path, headers=headers).status_code, expected)
                self.assertEqual(self.client.get(path+'/media/review-image', headers=headers).status_code, expected)
                self.assertEqual(self.client.get(path+'/replies', headers=headers).status_code, expected)
                self.assertEqual(self.client.get(path+'/media/review-reply', headers=headers).status_code, expected)
        self.assertEqual(self.client.get('/api/post/media/review-image', headers=student).status_code, 404)
        post.status = 2
        db.session.commit()
        self.assertEqual(self.client.get(path, headers=admin).status_code, 404)
        self.assertEqual(self.client.get(path+'/media/review-image', headers=admin).status_code, 404)
        self.assertEqual(self.client.get(path+'/replies', headers=admin).status_code, 404)

    def test_private_post_author_controls_and_access(self):
        from app.models import WarningRecord
        from app.models.media import CommunityMedia

        owner = self.headers('student')
        db.session.add(User(nickname='另一位学生', password='unused'))
        db.session.commit()
        other = {'Authorization': 'Bearer ' + create_access_token(identity='student:2')}
        teacher = self.headers('teacher')
        admin = self.headers('admin')

        analysis = dict(sentiment='负向', emergency='关注', valence=-2)
        with patch('app.api.post.analyze_sentiment', return_value=analysis) as infer, \
             patch('app.api.post.analyze_topic', return_value={'category': '生活'}), \
             patch('app.services.sentiment_fusion.sentiment_fusion', return_value=analysis), \
             patch('app.services.risk_recheck.apply_risk_recheck', side_effect=lambda t, result: result), \
             patch('app.api.post._refresh_search'):
            created = self.client.post('/api/post', headers=owner, json={
                'title': '私密题目', 'content': '私密正文', 'is_private': True,
            })
            self.assertEqual(created.status_code, 201, created.json)
            infer.assert_not_called()
            pid = created.json['data']['post_id']
            url = f'/api/post/{pid}'
            self.assertEqual(self.client.patch(url, headers=other, json={'title':'越权'}).status_code, 404)
            self.assertEqual(self.client.delete(url, headers=other).status_code, 404)
            self.assertEqual(self.client.patch(url, headers=owner, json={'is_private':False}).status_code, 200)
            infer.assert_called_once()
            self.assertEqual(self.client.get(url, headers=other).status_code, 200)
            db.session.add(CommunityMedia(id='privacy-test-media', post_id=pid, kind='image',
                                          mime='image/png', status='approved', position=0, payload=b'test'))
            db.session.commit()
            warning = WarningRecord.query.filter_by(post_id=pid).one()
            warning_url = f'/api/warning/{warning.id}'
            self.assertEqual(self.client.get(warning_url, headers=teacher).status_code, 200)

            hidden = self.client.patch(url, headers=owner, json={
                'title':'改后的私密题目', 'content':'改后的私密正文', 'is_private':True,
            })
            self.assertEqual(hidden.status_code, 200, hidden.json)
            infer.assert_called_once()
            self.assertEqual(self.client.get(url, headers=owner).json['data']['title'], '改后的私密题目')
            self.assertEqual(self.client.get(url, headers=owner).headers['Cache-Control'], 'private, no-store')
            self.assertEqual(self.client.get(url, headers=other).status_code, 404)
            my_posts = self.client.get('/api/user/activity/posts', headers=owner).json['data']['items']
            self.assertEqual([(item['post_id'], item['is_private']) for item in my_posts], [(pid, True)])
            self.assertEqual(self.client.get('/api/user/activity/posts', headers=other).json['data']['total'], 0)
            with patch('app.api.search.ml_search', return_value=([{'post_id': pid}], 1)):
                hybrid = self.client.get('/api/search/posts?q=私密', headers=other).json['data']
                self.assertEqual(hybrid['total'], 0)
            self.assertEqual(self.client.get(f'/api/admin/posts/{pid}', headers=admin).status_code, 404)
            self.assertEqual(self.client.get(warning_url, headers=teacher).status_code, 404)
            media_url = '/api/post/media/privacy-test-media'
            self.assertEqual(self.client.get(media_url, headers=owner).status_code, 200)
            self.assertEqual(self.client.get(media_url, headers=other).status_code, 404)
            self.assertEqual(self.client.get('/api/post/list', headers=other).json['data']['total'], 0)
            results = self.client.get('/api/post/search?q=私密', headers=other).json['data']
            self.assertEqual(results['total'], 0)
            self.assertEqual(self.client.delete(url, headers=owner).status_code, 200)
            self.assertEqual(self.client.get(url, headers=owner).status_code, 404)
            self.assertEqual(self.client.get(warning_url, headers=teacher).status_code, 404)

    def test_community_media_publish_directly_and_access(self):
        import base64, io, wave
        from PIL import Image
        from app.models.media import CommunityMedia
        img = io.BytesIO()
        Image.new('RGB', (20, 20), 'green').save(img, 'PNG')
        picture = dict(kind='image', mime='image/png', data=base64.b64encode(img.getvalue()).decode())
        audio = io.BytesIO()
        with wave.open(audio, 'wb') as out:
            out.setnchannels(1); out.setsampwidth(2); out.setframerate(8000); out.writeframes(b'\0' * 1600)
        voice = dict(kind='audio', mime='audio/wav', data=base64.b64encode(audio.getvalue()).decode())
        analysis = {'sentiment':'中性','emergency':'正常','valence':0, 'sentiment_confidence':.9}
        headers = self.headers('student')
        from app.services.community_media import prepare_media
        with patch('requests.post') as external_request:
            prepared = prepare_media([picture, voice])
            external_request.assert_not_called()
            self.assertEqual([item['status'] for item in prepared], ['approved', 'approved'])
            self.assertTrue(all(item['payload'] for item in prepared))
        with patch('app.api.post.analyze_sentiment', return_value=analysis), \
             patch('app.api.post.analyze_topic', return_value={'category':'生活'}), \
             patch('app.services.sentiment_fusion.sentiment_fusion', return_value=analysis), \
             patch('app.services.risk_recheck.apply_risk_recheck', side_effect=lambda t,s:s), \
             patch('threading.Thread'):
            res = self.client.post('/api/post', headers=headers, json={'title':'附件测试','content':'文字', 'media':[picture,picture,picture,voice]})
        self.assertEqual(res.status_code, 201, res.json)
        pid = res.json['data']['post_id']
        self.assertEqual(res.json['data']['media_summary'], {'rejected':0,'unavailable':0})
        detail = self.client.get(f'/api/post/{pid}', headers=headers).json['data']
        items = detail['media']
        self.assertEqual([x['status'] for x in items], ['approved','approved','approved','approved'])
        for item in items:
            path = '/api/post/media/' + item['id']
            response = self.client.get(path, headers=headers)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
            self.assertEqual(self.client.get(path).status_code, 401)
            self.assertTrue(db.session.get(CommunityMedia, item['id']).payload)
        # A legacy rejected attachment never had pixels persisted. Do not expose it.
        db.session.add(CommunityMedia(id='legacy-unavailable', post_id=pid,
                       kind='image', status='unavailable', position=4))
        db.session.commit()
        self.assertEqual(self.client.get('/api/post/media/legacy-unavailable', headers=headers).status_code, 404)
        with patch('app.api.reply.analyze_reply', return_value={'label':'友善'}), \
             patch('app.api.reply.analyze_sentiment', return_value=analysis), \
             patch('app.services.risk_recheck.apply_risk_recheck', side_effect=lambda t,s:s):
            response = self.client.post(f'/api/reply/{pid}', headers=headers, json={'content':'回复','media':[picture,voice]})
        self.assertEqual(response.status_code, 201, response.json)
        replies = self.client.get(f'/api/reply/post/{pid}', headers=headers).json['data']['items']
        self.assertEqual([m['status'] for m in replies[0]['media']], ['approved','approved'])
        self.assertEqual(self.client.get('/api/post/media/'+replies[0]['media'][0]['id'], headers=headers).status_code, 200)
        with patch('app.api.reply.analyze_reply', return_value={'label':'友善'}), \
             patch('app.api.reply.analyze_sentiment', return_value=analysis), \
             patch('app.services.risk_recheck.apply_risk_recheck', side_effect=lambda t,s:s):
            nested = self.client.post(f'/api/reply/{pid}', headers=headers,
                json={'content':'楼中楼回复','parent_id':response.json['data']['reply_id'],'media':[picture]})
        self.assertEqual(nested.status_code, 201, nested.json)
        attachment = CommunityMedia.query.filter_by(reply_id=nested.json['data']['reply_id']).one()
        self.assertEqual(attachment.status, 'approved')
        self.assertEqual(self.client.get('/api/post/media/'+attachment.id, headers=headers).status_code, 200)
        bad = self.client.post(f'/api/reply/{pid}', headers=headers, json={'content':'回复','media':[{'kind':'image','data':'aW52YWxpZA=='}]})
        self.assertEqual(bad.status_code, 400)

    def test_support_progress_follow_navigation_and_stats(self):
        from datetime import datetime, timedelta
        from app.models import PostReturn

        guest = User(nickname="关注测试", password="unused")
        old = datetime.utcnow() - timedelta(days=2)
        first = Post(user_id=1, category_id=1, title="公开求助", content="需要讨论",
                     seeking_support=True, create_time=old)
        ordinary = Post(user_id=1, category_id=1, title="普通分享", content="普通正文")
        crisis = Post(user_id=1, category_id=1, title="教师复核", content="测试",
                      seeking_support=True, emergency="紧急")
        db.session.add_all([guest, first, ordinary, crisis])
        db.session.commit()
        owner = self.headers("student")
        helper = {"Authorization": "Bearer " + create_access_token(identity=f"student:{guest.id}")}

        def data(method, url, headers=helper, payload=None, status=200):
            response = self.client.open(url, method=method, headers=headers, json=payload)
            self.assertEqual(response.status_code, status, response.json)
            return response.json.get("data")

        path = f"/api/post/{first.id}"
        waiting = "/api/post/list?support=waiting"
        seeking = "/api/post/list?support=seeking"
        self.assertEqual([p["post_id"] for p in data("GET", waiting)["items"]], [first.id])
        self.assertEqual(data("GET", seeking)["total"], 0)
        data("PUT", path + "/progress", payload={"text": "越权"}, status=403)
        data("PUT", path + "/follow", owner, status=403)
        for _ in range(2):
            data("PUT", path + "/follow")
            data("PUT", path + "/return", owner)
        self.assertEqual(PostReturn.query.count(), 1)
        self.assertTrue(data("GET", path)["following"])

        with patch("app.api.reply.analyze_reply", return_value={"label": "友善"}), \
             patch("app.api.reply.analyze_sentiment", return_value={"sentiment":"中性", "emergency":"正常", "valence":0}):
            reply = data("POST", f"/api/reply/{first.id}", payload={"content": "可以分几步试试"}, status=201)
        messages = "/api/user/activity/messages"
        self.assertTrue(any(row["reply_id"] == reply["reply_id"] and row["kind"] == "reply"
                            for row in data("GET", messages, owner)["items"]))
        self.assertEqual(data("GET", waiting)["total"], 0)
        self.assertEqual(data("GET", seeking)["total"], 1)
        with patch("app.api.search.ml_search", return_value=([], 0)):
            found = data("GET", "/api/search/posts?q=公开&support=seeking")["items"]
        self.assertEqual([p["post_id"] for p in found], [first.id])

        for text in ("已经试过第一条建议", "现在准备继续调整"):
            data("PUT", path + "/progress", owner, {"text": text})
        self.assertEqual(data("GET", path)["progress_text"], "现在准备继续调整")
        notifications = [r for r in data("GET", messages)["items"] if r["kind"] == "progress"]
        self.assertEqual(len(notifications), 1)
        following = "/api/user/activity/following"
        entries = data("GET", following)["items"]
        self.assertEqual([row["post_id"] for row in entries], [first.id])
        self.assertEqual(entries[0]["content"], data("GET", path)["progress_text"])
        self.assertEqual(data("GET", following, owner)["total"], 0)
        data("DELETE", path + "/follow")
        self.assertEqual(data("GET", following)["total"], 0)
        data("PUT", path + "/progress", owner, {"text": "已解决", "seeking_support": False})
        self.assertEqual(data("GET", seeking)["total"], 0)
        self.assertFalse(data("GET", path)["following"])
        self.assertEqual(len([r for r in data("GET", messages)["items"] if r["kind"] == "progress"]), 1)
        data("GET", "/api/dashboard/support-stats", status=403)
        stats = data("GET", "/api/dashboard/support-stats", self.headers("teacher"))
        self.assertEqual((stats["mature_posts"], stats["returning_authors"], stats["continued_posts"]), (1, 1, 1))
        first.status = 0
        db.session.commit()
        data("PUT", path + "/follow", status=404)
        data("GET", path, status=404)

    def test_invalid_community_payloads_return_json_error(self):
        post = Post(user_id=1, category_id=1, title="测试", content="有效帖子")
        db.session.add(post)
        db.session.commit()
        student = self.headers("student")
        cases = (
            ("/api/auth/register", ["invalid"], None),
            ("/api/auth/register", {"nickname": "测试注册", "password": 123456}, None),
            ("/api/auth/login", {"account": "测试", "password": "123456", "role": []}, None),
            ("/api/post", {"title": 5, "content": "正文"}, student),
            ("/api/post", {"title": "测试", "content": "正文", "tags": "a" * 256}, student),
            (f"/api/reply/{post.id}", {"content": ["非法"]}, student),
            (f"/api/reply/{post.id}", {"content": "有效文字", "parent_id": True}, student),
        )
        for route, payload, headers in cases:
            with self.subTest(route=route, payload=payload):
                response = self.client.post(route, json=payload, headers=headers)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json["code"], 1)

    def test_owner_pin_replaces_clears_and_keeps_helpful_mark(self):
        from app.models import Reply

        member = User(nickname="回帖者", password="unused")
        post = Post(user_id=1, category_id=1, title="求建议", content="测试帖子")
        db.session.add_all([member, post])
        db.session.flush()
        first = Reply(post_id=post.id, user_id=member.id, content="第一条", adopted=True)
        second = Reply(post_id=post.id, user_id=member.id, content="第二条")
        db.session.add_all([first, second])
        db.session.flush()
        child = Reply(post_id=post.id, user_id=member.id, parent_id=second.id, content="楼中楼")
        db.session.add(child)
        db.session.flush()
        db.session.add(Reply(post_id=post.id, user_id=member.id, parent_id=second.id, content="普通子回复"))
        db.session.commit()
        owner = self.headers("student")
        other = {"Authorization": "Bearer " + create_access_token(identity=f"student:{member.id}")}
        first_path = f"/api/reply/{first.id}/pin"
        child_path = f"/api/reply/{child.id}/pin"
        listing = f"/api/reply/post/{post.id}"

        self.assertEqual(self.client.put(first_path, headers=other).status_code, 403)
        self.assertEqual(self.client.put(first_path, headers=owner).status_code, 200)
        self.assertEqual(self.client.put(child_path, headers=owner).status_code, 200)
        self.assertEqual(self.client.put(child_path, headers=owner).status_code, 200)
        rows = self.client.get(listing, headers=other).json["data"]["items"]
        self.assertEqual(rows[0]["reply_id"], second.id)
        self.assertEqual(rows[0]["children"][0]["reply_id"], child.id)
        self.assertTrue(rows[0]["children"][0]["pinned"])
        self.assertFalse(rows[0]["children"][0]["can_pin"])
        self.assertTrue(rows[1]["adopted"])
        self.assertFalse(rows[1]["pinned"])
        self.assertEqual(self.client.delete(first_path, headers=owner).status_code, 200)
        self.assertTrue(db.session.get(Reply, child.id).pinned)
        self.assertEqual(self.client.delete(child_path, headers=owner).status_code, 200)
        self.assertEqual(Reply.query.filter_by(post_id=post.id, pinned=True).count(), 0)
        child.hidden = True
        db.session.commit()
        self.assertEqual(self.client.put(child_path, headers=owner).status_code, 404)

    def test_beijing_display_time(self):
        from datetime import datetime, timezone, timedelta
        from app.models import Reply
        from app.utils.time_util import format_beijing
        moment = datetime(2026, 12, 20, 16, 39)
        expected = "2026-12-21 00:39"
        self.assertIsNone(format_beijing(None))
        self.assertEqual(format_beijing(moment), expected)
        self.assertEqual(format_beijing(datetime(2026,12,21,1,39,tzinfo=timezone(timedelta(hours=9)))), expected)
        row = Post(user_id=1, category_id=1, title="时间检查", content="时间检查", create_time=moment)
        db.session.add(row)
        db.session.flush()
        db.session.add(Reply(post_id=row.id, user_id=1, content="回复", create_time=moment))
        db.session.commit()
        auth = self.headers("student")
        def get(path):
            r = self.client.get(path, headers=auth)
            self.assertEqual(r.status_code, 200, r.json)
            return r.json["data"]
        self.assertEqual(get(f"/api/post/{row.id}")["create_time"], expected)
        self.assertEqual(next(p for p in get("/api/post/list")["items"] if p["post_id"]==row.id)["create_time"], expected)
        self.assertEqual(get(f"/api/reply/post/{row.id}")["items"][0]["create_time"], expected)
        with patch("app.api.search.ml_search", return_value=([], 0)):
            result = get("/api/search/posts?q=时间检查")["items"][0]
            self.assertEqual(result["create_time"], expected)
            self.assertEqual(result["created_at"], "2026-12-20T16:39:00Z")
        self.assertEqual(db.session.get(Post, row.id).create_time, moment)

    def test_equipped_avatar_is_shared_and_exclusive(self):
        from app.models import Reply
        user = db.session.get(User, 1)
        user.points = 100
        post = Post(user_id=1, category_id=1, title="头像检查", content="头像检查")
        db.session.add(post)
        db.session.flush()
        db.session.add(Reply(post_id=post.id, user_id=1, content="回复"))
        db.session.commit()
        auth = self.headers("student")
        shop = "/api/user/rewards/points/"
        def appearances():
            def get(path, headers=auth):
                response = self.client.get(path, headers=headers)
                self.assertEqual(response.status_code, 200, response.json)
                return response.json["data"]
            with patch('app.api.search.ml_search', return_value=([], 0)):
                return [
                    get("/api/user/profile")["appearance"],
                    next(p for p in get("/api/post/list")["items"] if p["post_id"] == post.id)["appearance"],
                    get(f"/api/post/{post.id}")["appearance"],
                    get("/api/post/search?q=头像检查")["items"][0]["appearance"],
                    get("/api/search/posts?q=头像检查")["items"][0]["appearance"],
                    get(f"/api/reply/post/{post.id}")["items"][0]["appearance"],
                    get(f"/api/admin/posts/{post.id}/replies", self.headers("admin"))["items"][0]["appearance"],
                ]
        self.assertTrue(all(not a for a in appearances()))
        for item in ("avatar_sprout", "avatar_otter", "frame_mint"):
            self.assertEqual(self.client.post(shop + item, headers=auth).status_code, 200)
        self.assertTrue(all(not a for a in appearances()))
        for item in ("avatar_sprout", "avatar_otter", "frame_mint"):
            self.assertEqual(self.client.put(shop + item, headers=auth, json={"equipped":True}).status_code, 200)
        self.assertTrue(all(a["avatar"]["id"] == "avatar_otter" and a["frame"]["id"] == "frame_mint" for a in appearances()))
        owned = self.client.get(shop.rstrip("/"), headers=auth).json["data"]["items"]
        self.assertEqual([i["id"] for i in owned if i["kind"]=="avatar" and i["equipped"]], ["avatar_otter"])
        self.assertEqual(self.client.put(shop + "avatar_otter", headers=auth, json={"equipped":False}).status_code, 200)
        self.assertTrue(all("avatar" not in a and a["frame"]["id"] == "frame_mint" for a in appearances()))

    def test_reward_wallets_and_pair_abuse(self):
        from app.models import Reply, HelpCredit, PointRecord
        from app.services.point_service import add_points

        first = db.session.get(User, 1)
        first.points = 30
        guest = User(nickname="互助测试", password="unused", points=30)
        db.session.add(guest)
        db.session.flush()
        posts = [Post(user_id=uid, category_id=1, title="测试", content="测试正文")
                 for uid in (first.id, first.id, guest.id)]
        db.session.add_all(posts)
        db.session.flush()
        replies = [Reply(post_id=post.id, user_id=uid, content="测试回复")
                   for post, uid in zip(posts, (guest.id, guest.id, first.id))]
        db.session.add_all(replies)
        db.session.commit()
        owner = self.headers("student")
        other = {"Authorization": "Bearer " + create_access_token(identity=f"student:{guest.id}")}
        endpoint = "/api/user/rewards/"

        self.assertEqual(self.client.post(endpoint + "points/title_listener", headers=owner).status_code, 404)
        self.assertEqual(self.client.post(endpoint + "help/avatar_sprout", headers=owner).status_code, 404)
        self.assertEqual(self.client.post(endpoint + "help/title_listener", headers=owner).status_code, 409)
        self.assertEqual(self.client.put(endpoint + "points/avatar_sprout", headers=owner,
                                         json={"equipped": True}).status_code, 409)
        for _ in range(2):
            self.assertEqual(self.client.post(endpoint + "points/avatar_sprout", headers=owner)
                             .json["data"]["balance"], 15)
        self.assertEqual(PointRecord.query.filter_by(action="redeem_cosmetic").count(), 1)
        self.assertEqual(add_points(first.id, "post", unique_source="same"), 5)
        self.assertEqual(add_points(first.id, "post", unique_source="same"), 0)

        self.assertEqual(self.client.put(f"/api/reply/{replies[0].id}/adopt", headers=other).status_code, 403)
        for reply, headers in zip(replies, (owner, owner, other)):
            self.assertEqual(self.client.put(f"/api/reply/{reply.id}/adopt", headers=headers).status_code, 200)
        self.assertEqual(HelpCredit.query.count(), 1)
        self.assertEqual(self.client.get(endpoint + "help", headers=owner).json["data"]["balance"], 0)
        for _ in range(2):
            self.assertEqual(self.client.post(endpoint + "help/title_listener", headers=other)
                             .json["data"]["balance"], 0)
        self.assertEqual(self.client.put(endpoint + "help/title_listener", headers=other,
                                         json={"equipped": True}).status_code, 200)
        visible = self.client.get(f"/api/reply/post/{posts[0].id}", headers=owner).json["data"]["items"][0]
        self.assertEqual(visible["appearance"]["title"]["id"], "title_listener")
        self.assertEqual(visible["author_nickname"], guest.nickname)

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

    def test_reply_tone_confirmation_and_rewards(self):
        from app.models import Reply, WarningRecord
        from app.services.review import review_discussion
        from datetime import datetime
        post = Post(user_id=1, category_id=1, title="讨论", content="考试问题")
        db.session.add_all([post, User(nickname="同学的乙乙", password="unused")])
        db.session.commit()
        guest = {"Authorization":"Bearer "+create_access_token(identity="student:2")}
        def send(text, confirmation=None):
            return self.client.post("/api/reply/1", headers=guest,
                                    json=dict(content=text, confirmation=confirmation))
        with patch("app.api.reply.analyze_reply", return_value=dict(label="攻击")) as classify, \
             patch("app.api.reply.similarity", return_value=(.8,"vector")), \
             patch("app.api.reply.analyze_sentiment", return_value=dict(emergency="正常",valence=0)):
            for text in ("措辞测试甲","措辞测试乙"):
                before = Reply.query.count()
                response = send(text)
                self.assertEqual(response.status_code,409)
                token = response.json["confirmation"]
                self.assertEqual(send(text+"修改", token).status_code,409)
                self.assertEqual(Reply.query.count(),before)
                sent = send(text,token)
                self.assertEqual(sent.status_code,201,sent.json)
                self.assertEqual(sent.json["data"]["reply_points"],0)
                self.assertEqual(send(text,token).status_code,409)
            classify.return_value = dict(label="友善")
            warm = send("我可以陪你一起复习考试")
            self.assertEqual(warm.json["data"]["reply_points"],3)
        details = self.client.get("/api/reply/post/1",headers=self.headers("student")).json["data"]
        self.assertEqual(details["atmosphere"],dict(assessed=3,friendly=1))
        self.assertNotIn("攻击",str(details))
        review_discussion(post,dict(delta=0),datetime.utcnow())
        self.assertEqual(WarningRecord.query.count(),0)
        for _ in range(2):
            review_discussion(post,dict(delta=-.3),datetime.utcnow())
        self.assertEqual(WarningRecord.query.count(),1)
        filtered = self.client.get("/api/admin/manage/replies?tone=攻击",headers=self.headers("admin"))
        self.assertEqual(filtered.json["data"]["total"],2)

    def test_community_interactions(self):
        from app.models import Reply, Collect, PointRecord
        from app.models.incentive import Inbox
        db.session.add_all([User(nickname="同学的乙乙",password="unused"),User(nickname="同学的丙丙",password="unused"),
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
        self.assertEqual(self.client.put("/api/user/profile",json={"nickname":"同学的丙丙"},headers=guest).status_code,409)
        self.assertEqual(self.client.put("/api/user/profile",json={"nickname":"全新的名字"},headers=guest).status_code,200)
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
        res = self.client.post("/api/auth/login",json=dict(role="student",account="测试的用户",password="after123"))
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
        self.assertEqual(get("reply/post/1")["items"][0]["author_nickname"],"秘密账号")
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

    def test_public_names_follow_rename(self):
        from app.models import Reply
        db.session.add(Post(id=1,user_id=1,category_id=1,title="hello",content="hello",status=1))
        db.session.add(Reply(id=1,user_id=1,post_id=1,content="first"))
        db.session.add(Reply(id=2,user_id=1,post_id=1,parent_id=1,content="second"))
        db.session.commit()
        headers = self.headers("student")
        def get(path):
            return self.client.get("/api/"+path,headers=headers).json["data"]
        self.assertEqual(get("post/list")["items"][0]["author_nickname"],"测试的用户")
        self.assertEqual(self.client.put("/api/user/profile",json={"nickname":"Sky的77"},headers=headers).status_code,200)
        with patch("app.api.search.ml_search",return_value=([],None)):
            for path in ("post/list","post/search?q=hello","search/posts?q=hello"):
                self.assertEqual(get(path)["items"][0]["author_nickname"],"Sky的77")
        self.assertEqual(get("post/1")["author_nickname"],"Sky的77")
        reply = get("reply/post/1")["items"][0]
        self.assertEqual(reply["author_nickname"],"Sky的77")
        self.assertEqual(reply["children"][0]["reply_to_nickname"],"Sky的77")
        self.assertEqual(reply["children"][0]["author_nickname"],"Sky的77")
        self.client.put("/api/user/collect/1",headers=headers)
        self.assertTrue(get("post/list")["items"][0]["collected"])

    def test_withdraw_and_account_name(self):

        db.session.add(Post(id=1,user_id=1,category_id=1,title="标题",content="原文"))
        db.session.commit()
        student = self.headers("student")
        path = "/api/post/1"
        self.assertEqual(self.client.get(path,headers=student).json["data"]["author_nickname"],"测试的用户")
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
        tables = [s for s in statements if s.lstrip().startswith("CREATE TABLE")]
        self.assertEqual(len(tables), len(db.metadata.tables))
        self.assertIn("CREATE INDEX ix_help_credit_recipient_id", "\n".join(statements))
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

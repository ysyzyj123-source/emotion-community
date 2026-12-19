from datetime import datetime, timedelta
from unittest import TestCase
from flask_jwt_extended import create_access_token
from werkzeug.security import generate_password_hash
from app import create_app, db
from app.models import Teacher, User, Category, Post, SupportCase, ConsultationSlot, ConsultationBooking, TeacherResponse
from test_engineering import TestConfig


class TeacherProfileTests(TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        self.client = self.app.test_client()
        db.session.add_all([Teacher(job_no='T1', name='张老师', password=generate_password_hash('test-old')),
                            Teacher(job_no='T2', name='李老师', password=generate_password_hash('test-old')),
                            User(nickname='测试的学生', password='unused'), Category(name='生活')])
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.ctx.pop()

    def login(self, account='T1', password='test-old'):
        return self.client.post('/api/auth/login', json={'role':'teacher', 'account':account, 'password':password})

    def headers(self, account='T1', password='test-old'):
        return {'Authorization':'Bearer '+self.login(account, password).json['data']['token']}

    def test_profile_counts_are_teacher_scoped(self):
        db.session.add(Post(user_id=1, category_id=1, title='求助', content='测试正文'))
        for uid, origin, status in [(1,'request','pending'), (1,'request','active'), (1,'invitation','pending'), (2,'request','pending')]:
            db.session.add(SupportCase(student_id=1, teacher_id=uid, origin=origin, status=status, introduction='private'))
        for uid in (1,2):
            db.session.add(ConsultationSlot(teacher_id=uid, starts_at=datetime.utcnow()+timedelta(days=1), mode='线上'))
            db.session.add(TeacherResponse(post_id=1, teacher_id=uid, content='回复'))
        db.session.flush()
        for uid in (1,2):
            db.session.add(ConsultationBooking(slot_id=uid, student_id=1, status='pending', reason='private'))
        db.session.commit()
        result = self.client.get('/api/user/profile', headers=self.headers())
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json['data'], {'role':'teacher', 'name':'张老师', 'account':'T1',
            'overview':{'pending_cases':1,'active_cases':1,'pending_bookings':1,'responses':1}})
        other = self.client.get('/api/user/profile', headers=self.headers('T2')).json['data']
        self.assertEqual(other['overview']['active_cases'], 0)
        self.assertEqual(self.client.put('/api/user/profile', headers=self.headers(), json={'nickname':'新的名字'}).status_code, 403)

    def test_password_change_revokes_only_own_sessions(self):
        auth, other = self.headers(), self.headers('T2')
        path = '/api/user/password'
        self.assertEqual(self.client.put(path, headers=auth, json=[]).status_code, 400)
        self.assertEqual(self.client.put(path, headers=auth, json={'old':'wrong','new':'test-new'}).status_code, 400)
        self.assertEqual(self.client.put(path, headers=auth, json={'old':'test-old','new':'test-old'}).status_code, 400)
        self.assertEqual(self.client.put(path, headers=auth, json={'old':'test-old','new':'test-new'}).status_code, 200)
        self.assertEqual(self.client.get('/api/user/profile', headers=auth).status_code, 401)
        self.assertEqual(self.client.get('/api/user/profile', headers=other).status_code, 200)
        self.assertNotEqual(self.login().json['code'], 0)
        self.assertEqual(self.client.get('/api/user/profile', headers=self.headers(password='test-new')).status_code, 200)
        legacy = {'Authorization':'Bearer '+create_access_token(identity='teacher:1')}
        self.assertEqual(self.client.get('/api/user/profile', headers=legacy).status_code, 401)

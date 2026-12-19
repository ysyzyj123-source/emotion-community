"""初始账号种子脚本：创建老师和管理员演示账号。

用法（在 backend 目录下执行）：
    .venv\\Scripts\\python.exe scripts\\seed_accounts.py
"""
import sys, os
from getpass import getpass
from werkzeug.security import generate_password_hash

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app import create_app, db
from app.models import User, Teacher, Admin
from app.services.nickname import ADMIN_NICKNAME


def seed():
    app = create_app()
    with app.app_context():
        # 心理辅导老师
        if not Teacher.query.filter_by(job_no="T1001").first():
            db.session.add(Teacher(
                job_no="T1001", name="张老师",
                password=generate_password_hash("123456"), role="teacher",
            ))
            print("已创建老师 T1001 / 123456")

        # 系统管理员
        if not Admin.query.filter_by(username=ADMIN_NICKNAME).first() and not Admin.query.filter_by(username="admin").first():
            if User.query.filter_by(nickname=ADMIN_NICKNAME).first():
                raise RuntimeError("管理员保留昵称已被学生使用")
            password = getpass("演示管理员密码：")
            if not password or len(password) > 128:
                raise ValueError("管理员密码不能为空且最长 128 位")
            db.session.add(Admin(
                username=ADMIN_NICKNAME, password=generate_password_hash(password),
            ))
            print("已创建管理员 " + ADMIN_NICKNAME)

        db.session.commit()
        print("种子账号完成")


if __name__ == "__main__":
    seed()

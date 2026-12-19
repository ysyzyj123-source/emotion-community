"""迁移或重置保留的演示管理员账号（密码只以哈希形式存储）。"""
import sys, os
from getpass import getpass
from werkzeug.security import generate_password_hash

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app import create_app, db
from app.models import Admin, User
from app.services.nickname import ADMIN_NICKNAME


def reset(password):
    if not password or len(password) > 128:
        raise ValueError("密码不能为空且最长 128 位")
    app = create_app()
    with app.app_context():
        if User.query.filter_by(nickname=ADMIN_NICKNAME).first():
            raise RuntimeError("保留昵称已被学生使用，请先处理该昵称冲突")
        admin = Admin.query.filter_by(username=ADMIN_NICKNAME).first()
        if not admin:
            admin = Admin.query.filter_by(username="admin").first()
        if not admin:
            admin = Admin(username=ADMIN_NICKNAME)
            db.session.add(admin)
        admin.username = ADMIN_NICKNAME
        admin.password = generate_password_hash(password)
        db.session.commit()
        print("管理员账号已更新：" + ADMIN_NICKNAME)


if __name__ == "__main__":
    reset(sys.stdin.readline().rstrip("\r\n") if "--stdin" in sys.argv else getpass("管理员新密码："))

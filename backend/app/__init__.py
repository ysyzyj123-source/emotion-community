"""应用工厂：创建 Flask 应用。"""
from flask import Flask
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import JWTManager
from redis import Redis

from config import Config

db = SQLAlchemy()
jwt = JWTManager()
cors = CORS()


def _validate_config(app):
    """阻止生产环境误用仓库内的开发默认凭据。"""
    if app.config["DEBUG"] or app.config.get("TESTING"):
        return
    bad = []
    if app.config.get("SECRET_KEY_IS_EPHEMERAL"):
        bad.append("SECRET_KEY")
    if app.config.get("MYSQL_PASSWORD") == "root":
        bad.append("MYSQL_PASSWORD")
    if bad:
        raise RuntimeError("生产环境必须通过 .env 配置安全值: " + ", ".join(bad))


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    _validate_config(app)

    # 初始化扩展
    db.init_app(app)
    jwt.init_app(app)

    @jwt.token_in_blocklist_loader
    def revoked(header, claims):
        role, _, uid = str(claims.get("sub", "")).partition(":")
        if role == "admin":
            from .models import Admin
            from .utils.auth_util import admin_session_version
            admin = db.session.get(Admin, int(uid)) if uid.isdecimal() else None
            return not admin or claims.get("version") != admin_session_version(admin)
        if role == "teacher":
            from .models import Teacher
            from .utils.auth_util import teacher_session_version
            teacher = db.session.get(Teacher, int(uid)) if uid.isdecimal() else None
            return not teacher or claims.get("version") != teacher_session_version(teacher)
        if role != "student":
            return False
        from .models import User
        student = db.session.get(User, int(uid)) if uid.isdecimal() else None
        return (not student or student.status != 1 or
                claims.get("version", 0) != (student.session_version or 0))

    cors.init_app(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})

    # 全局 Redis 客户端
    app.redis = Redis(socket_timeout=0.2, socket_connect_timeout=0.2,
        host=app.config["REDIS_HOST"],
        port=app.config["REDIS_PORT"],
        db=app.config["REDIS_DB"],
        decode_responses=True,
    )

    # 注册蓝图
    from .api.auth import auth_bp
    from .api.user import user_bp
    from .api.post import post_bp
    from .api.reply import reply_bp
    from .api.warning import warning_bp
    from .api.admin import admin_bp
    from .api.dashboard import dashboard_bp
    from .api.search import search_bp
    from .api.wellbeing import wellbeing_bp
    from .api.support import support_bp
    from .api.app_release import app_release_bp

    from .api import evolution
    from .api import teacher_application  # register certification routes
    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(user_bp, url_prefix="/api/user")
    app.register_blueprint(post_bp, url_prefix="/api/post")
    app.register_blueprint(reply_bp, url_prefix="/api/reply")
    app.register_blueprint(warning_bp, url_prefix="/api/warning")
    app.register_blueprint(admin_bp, url_prefix="/api/admin")
    app.register_blueprint(dashboard_bp, url_prefix="/api/dashboard")
    app.register_blueprint(search_bp, url_prefix="/api/search")
    app.register_blueprint(wellbeing_bp, url_prefix="/api/wellbeing")
    app.register_blueprint(support_bp, url_prefix="/api/support")
    app.register_blueprint(app_release_bp, url_prefix="/api/app")

    if app.config["AUTO_CREATE_TABLES"]:
        with app.app_context():
            db.create_all()

    @app.get("/api/health")
    def health():
        from sqlalchemy import text
        from sqlalchemy.exc import SQLAlchemyError

        try:
            db.session.execute(text("SELECT 1"))
        except SQLAlchemyError:
            return {"status": "unavailable"}, 503
        return {"status": "ok"}

    return app

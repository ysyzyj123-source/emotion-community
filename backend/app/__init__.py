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
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})

    # 全局 Redis 客户端
    app.redis = Redis(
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

    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(user_bp, url_prefix="/api/user")
    app.register_blueprint(post_bp, url_prefix="/api/post")
    app.register_blueprint(reply_bp, url_prefix="/api/reply")
    app.register_blueprint(warning_bp, url_prefix="/api/warning")
    app.register_blueprint(admin_bp, url_prefix="/api/admin")
    app.register_blueprint(dashboard_bp, url_prefix="/api/dashboard")
    app.register_blueprint(search_bp, url_prefix="/api/search")

    if app.config["AUTO_CREATE_TABLES"]:
        with app.app_context():
            db.create_all()

    return app

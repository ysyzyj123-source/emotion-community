"""项目配置。可通过环境变量覆盖，便于部署。"""
import os
import secrets
from datetime import timedelta

from dotenv import load_dotenv

# 加载 backend 目录下的 .env（若存在）
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))


class Config:
    MAX_CONTENT_LENGTH = 32 * 1024 * 1024
    # === 基础 ===
    _CONFIGURED_SECRET = os.getenv("SECRET_KEY", "")
    SECRET_KEY_IS_EPHEMERAL = not _CONFIGURED_SECRET or _CONFIGURED_SECRET == "dev-secret-key-change-me"
    SECRET_KEY = secrets.token_urlsafe(48) if SECRET_KEY_IS_EPHEMERAL else _CONFIGURED_SECRET
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"
    AUTO_CREATE_TABLES = os.getenv("AUTO_CREATE_TABLES", "0") == "1"
    CORS_ORIGINS = [item.strip() for item in os.getenv(
        "CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173"
    ).split(",") if item.strip()]

    # === MySQL ===
    MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT = os.getenv("MYSQL_PORT", "3306")
    MYSQL_USER = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "root")
    MYSQL_DB = os.getenv("MYSQL_DB", "emotion_community")

    SQLALCHEMY_DATABASE_URI = (
        f"mysql+pymysql://{MYSQL_USER}:{MYSQL_PASSWORD}"
        f"@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DB}?charset=utf8mb4"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # === Redis ===
    REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
    REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
    REDIS_DB = int(os.getenv("REDIS_DB", "0"))

    # === Teacher certification email ===
    SMTP_HOST = os.getenv("SMTP_HOST", "smtp.qq.com")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")

    # === JWT ===
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY") or SECRET_KEY
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(days=7)

    # === 模型服务 ===
    # 情感分析 / 话题分流服务独立部署，通过 HTTP 调用
    ML_SENTIMENT_URL = os.getenv("ML_SENTIMENT_URL", "http://127.0.0.1:5051/predict")
    ML_TOPIC_URL = os.getenv("ML_TOPIC_URL", "http://127.0.0.1:5052/predict")
    ML_REPLY_URL = os.getenv("ML_REPLY_URL", "http://127.0.0.1:5053/predict")  # 回复友善度(攻击值/阳光值)
    ML_SEARCH_URL = os.getenv("ML_SEARCH_URL", "http://127.0.0.1:5054/search")  # Hybrid 搜索(5054)
    ML_SEARCH_REINDEX_URL = os.getenv("ML_SEARCH_REINDEX_URL", "http://127.0.0.1:5054/index/reindex")

    # === 业务参数（开题报告中的默认值）===
    # 预警阈值：score >= theta 判定高风险
    WARNING_THETA = float(os.getenv("WARNING_THETA", "0.6"))
    # 情感分析异步任务队列名
    TASK_QUEUE = os.getenv("TASK_QUEUE", "ml_pipeline")

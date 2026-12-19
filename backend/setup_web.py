"""One-time, local-only production database account and signing keys."""
import secrets
from pathlib import Path
from config import Config
import pymysql
from dotenv import dotenv_values

path = Path(__file__).with_name('.env.web.local')


def configure():
    if path.exists():
        values = dotenv_values(path)
        if (values.get("MYSQL_USER") != "empathia_web" or
                any(len(values.get(k) or "") < 32 for k in ("MYSQL_PASSWORD", "SECRET_KEY", "JWT_SECRET_KEY"))):
            raise RuntimeError("Incomplete .env.web.local; review it before continuing.")
        return
    if Config.MYSQL_HOST not in ("127.0.0.1", "localhost") or Config.MYSQL_DB != "emotion_community":
        raise RuntimeError("Automatic setup only supports the local emotion_community database.")
    password = secrets.token_urlsafe(36)
    settings = dict(MYSQL_USER="empathia_web", MYSQL_PASSWORD=password,
                    SECRET_KEY=secrets.token_urlsafe(48), JWT_SECRET_KEY=secrets.token_urlsafe(48))
    with pymysql.connect(host=Config.MYSQL_HOST, port=int(Config.MYSQL_PORT),
                         user=Config.MYSQL_USER, password=Config.MYSQL_PASSWORD) as conn:
        with conn.cursor() as cur:
            cur.execute("CREATE USER 'empathia_web'@'localhost' IDENTIFIED BY %s", (password,))
            try:
                cur.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON emotion_community.* TO 'empathia_web'@'localhost'")
                with pymysql.connect(host=Config.MYSQL_HOST, port=int(Config.MYSQL_PORT),
                                     user="empathia_web", password=password, database=Config.MYSQL_DB) as test:
                    with test.cursor() as probe:
                        probe.execute("SELECT 1 FROM user LIMIT 1")
                with path.open("x", encoding="utf-8") as out:
                    for key, value in settings.items():
                        print(key + "=" + value, file=out)
            except Exception:
                cur.execute("DROP USER 'empathia_web'@'localhost'")
                raise
    print("Created local Web credentials. Keep backend/.env.web.local private.")


if __name__ == "__main__":
    configure()

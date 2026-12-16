"""Create a local MySQL snapshot before maintenance. Never print credentials."""
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import subprocess
from config import Config


def backup():
    folder = Path(__file__).resolve().parents[1] / "backups"
    folder.mkdir(exist_ok=True,mode=0o700)
    path = folder / datetime.now(timezone.utc).strftime("community-%Y%m%dT%H%M%S%fZ.sql")
    temp = path.with_suffix(".partial")
    with temp.open("xb") as out:
        subprocess.run(["mysqldump", "--single-transaction", "--no-tablespaces",
                        "--set-gtid-purged=OFF","--default-character-set=utf8mb4",
                        "--host="+Config.MYSQL_HOST, "--port="+str(Config.MYSQL_PORT),
                        "--user="+Config.MYSQL_USER, Config.MYSQL_DB],
                       stdout=out,env=dict(os.environ,MYSQL_PWD=Config.MYSQL_PASSWORD),check=True)
    with temp.open("rb") as source:
        digest = hashlib.file_digest(source,"sha256").hexdigest()
        source.seek(max(0,temp.stat().st_size-1024))
        if b"Dump completed" not in source.read():
            raise RuntimeError("备份缺少完成标记")
    temp.rename(path)
    path.with_suffix(".sha256").write_text(digest+"  "+path.name+"\n",encoding="ascii")
    print("已备份",path)
    return path


if __name__=="__main__":
    backup()

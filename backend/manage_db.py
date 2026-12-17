"""数据库维护：schema 输出当前 ORM 建表 SQL；plan 只读预览；upgrade 执行兼容升级。

不调用 create_app，避免检查阶段隐式 create_all。升级前请备份数据库。
MySQL DDL 隐式提交；脚本不删表、不删列，失败后修正原因可再次运行。
"""
import argparse
from flask import Flask
from sqlalchemy import inspect, text
from sqlalchemy.schema import CreateTable, CreateColumn, CreateIndex
from sqlalchemy.dialects import mysql

from app import db
from app import models  # noqa: F401 — 注册所有 ORM 表
from config import Config


def schema_sql():
    dialect = mysql.dialect()
    return "\n\n".join(
        str(CreateTable(table, if_not_exists=True).compile(dialect=dialect)).strip()
        + " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;"
        for table in db.metadata.sorted_tables
    )


def upgrade_plan(connection):
    """仅支持已知旧版的增量变更；未知不兼容结构须人工核对。"""
    inspector = inspect(connection)
    existing = set(inspector.get_table_names())
    statements = []
    # 补齐旧表的可空字段。缺失非空字段不能猜测历史值。
    for table in db.metadata.sorted_tables:
        if table.name not in existing:
            continue
        columns = {c["name"]: c for c in inspector.get_columns(table.name)}
        if table.name == "inbox" and not columns["post_id"]["nullable"]:
            statements.append("ALTER TABLE inbox MODIFY COLUMN post_id INTEGER NULL")
        if table.name == "warning":
            for old, new in (("handler", "handled_by"), ("handle_time", "handled_at"),
                             ("handle_note", "handle_remark")):
                if old in columns and new not in columns:
                    definition = str(CreateColumn(table.c[new]).compile(dialect=connection.dialect))
                    statements.append(f"ALTER TABLE `warning` CHANGE COLUMN `{old}` {definition}")
                    columns[new] = columns.pop(old)
            status_type = columns.get("status", {}).get("type")
            if not isinstance(status_type, mysql.VARCHAR):
                statements.append("ALTER TABLE `warning` MODIFY COLUMN `status` VARCHAR(20) DEFAULT 'pending'")
            statements.append("UPDATE `warning` SET `status` = CASE CAST(`status` AS CHAR) "
                              "WHEN '0' THEN 'pending' WHEN '1' THEN 'following' WHEN '2' THEN 'resolved' "
                              "ELSE 'pending' END WHERE `status` IS NULL OR CAST(`status` AS CHAR) IN ('0','1','2')")
        for column in table.columns:
            if column.name in columns:
                continue
            if not column.nullable or column.primary_key:
                raise RuntimeError(f"需人工迁移非空字段: {table.name}.{column.name}")
            definition = str(CreateColumn(column).compile(dialect=connection.dialect))
            statements.append(f"ALTER TABLE `{table.name}` ADD COLUMN {definition}")
        if table.name in ("user", "teacher", "admin"):
            password_type = columns["password"]["type"]
            if (getattr(password_type, "length", 0) or 0) < 255:
                statements.append(f"ALTER TABLE `{table.name}` MODIFY COLUMN `password` VARCHAR(255) NOT NULL")
        if table.name == "user":
            if not columns["student_no"]["nullable"]:
                statements.append("ALTER TABLE `user` MODIFY COLUMN `student_no` VARCHAR(32) NULL")
            unique_sets = {tuple(c["column_names"]) for c in inspector.get_unique_constraints("user")}
            if ("nickname",) not in unique_sets:
                duplicate = connection.execute(text("SELECT 1 FROM `user` GROUP BY nickname HAVING COUNT(*) > 1 LIMIT 1")).first()
                if duplicate:
                    raise RuntimeError("存在重复昵称，请先人工处理；未执行迁移")
                statements.append("ALTER TABLE `user` ADD CONSTRAINT `uq_user_nickname` UNIQUE (`nickname`)")
    for table in db.metadata.sorted_tables:
        if table.name not in existing:
            statements.append(str(CreateTable(table).compile(dialect=connection.dialect))
                              + " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4")
            if table.name == "help_credit":
                statements.extend(str(CreateIndex(index).compile(dialect=connection.dialect))
                                  for index in table.indexes)
    return statements


def backfill_help_credits(connection):
    """Seed one credit for the earliest surviving adoption per account pair."""
    from app.models import HelpCredit, Post, Reply
    from app.services.rewards import pair_key
    known = set(connection.execute(db.select(HelpCredit.pair_key)).scalars())
    adoptions = connection.execute(
        db.select(Post.user_id, Reply.user_id).join(Reply, Reply.post_id == Post.id)
        .where(Reply.adopted.is_(True), Reply.hidden.isnot(True), Post.user_id != Reply.user_id)
        .order_by(Reply.create_time, Reply.id)
    )
    credits = []
    for giver, recipient in adoptions:
        pair = pair_key(giver, recipient)
        if pair not in known:
            known.add(pair)
            credits.append({"pair_key": pair, "recipient_id": recipient})
    if credits:
        connection.execute(HelpCredit.__table__.insert(), credits)
    return len(credits)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("schema", "plan", "upgrade"))
    args = parser.parse_args()
    if args.command == "schema":
        print("-- Generated from current ORM; select the target database before running.\n" + schema_sql())
        return
    app = Flask(__name__)
    app.config.from_object(Config)
    db.init_app(app)
    with app.app_context(), db.engine.connect() as connection:
        if connection.dialect.name != "mysql":
            raise RuntimeError("plan/upgrade 仅支持 MySQL")
        statements = upgrade_plan(connection)
        for statement in statements:
            print(statement.strip() + ";")
        if args.command == "upgrade":
            for statement in statements:
                connection.execute(text(statement))
            print(f"历史互助认可补记：{backfill_help_credits(connection)} 条")
            connection.commit()
            print("数据库兼容升级完成。历史情感分值需单独核对，不自动猜测单位。")


if __name__ == "__main__":
    main()

"""Migrate legacy student login names without changing IDs, passwords or relationships.

Usage: python scripts/migrate_nicknames.py --apply
The local backup contains old/new names only (no passwords or tokens).
"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import create_app, db
from app.models import User
from app.services.nickname import valid_nickname, letter_code
from config import Config


def plan(users):
    occupied = {u.nickname.casefold() for u in users if valid_nickname(u.nickname)}
    changes = []
    for u in users:
        old = u.nickname
        if valid_nickname(old):
            continue
        # Keep portions of existing names where possible.
        midpoint = max(1, min(6, len(old) // 2))
        candidates = [old[:midpoint] + "的" + old[midpoint:],
                      old[:2] + "的" + old[-2:]]
        sequence = u.id
        while True:
            new = candidates.pop(0) if candidates else "新友的" + letter_code(sequence)
            if not candidates:
                sequence += 1
            if valid_nickname(new) and new.casefold() not in occupied:
                break
        occupied.add(new.casefold())
        changes.append({"user_id": u.id, "old": old, "new": new})
    return changes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    Config.AUTO_CREATE_TABLES = False
    with create_app().app_context():
        users = User.query.order_by(User.id).all()
        changes = plan(users)
        print(f"Students: {len(users)}; names requiring migration: {len(changes)}")
        if not args.apply or not changes:
            return
        backup = ROOT / "backups" / ("nickname-migration-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".json")
        backup.parent.mkdir(exist_ok=True)
        # Exclusive create so a previous mapping can never be overwritten.
        with backup.open("x", encoding="utf-8") as file:
            json.dump({"changes": changes}, file, ensure_ascii=False, indent=2)
        try:
            by_id = {u.id: u for u in users}
            for item in changes:
                by_id[item["user_id"]].nickname = item["new"]
            db.session.flush()
            assert all(valid_nickname(u.nickname) for u in users)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
        print(f"Migrated {len(changes)} students. Mapping: {backup}")
        for item in changes:
            if item["old"] == "零零零零零零":
                print("Demo login:", item["new"])


if __name__ == "__main__":
    main()

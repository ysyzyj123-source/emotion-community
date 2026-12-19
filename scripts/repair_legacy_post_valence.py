"""Repair only provable legacy -1..1 post scores; backup before writing."""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from app import create_app, db
from app.models import Post, SentimentResult, PostSentimentState
from app.services.dynamic_sentiment import update_post_dynamic_sentiment
from config import Config


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    Config.AUTO_CREATE_TABLES = False
    with create_app().app_context():
        rows = db.session.query(SentimentResult, Post).join(
            Post, Post.id == SentimentResult.target_id
        ).filter(SentimentResult.target_type == 'post').all()
        candidates = [(r, p) for r, p in rows if r.valence is not None and p.emotion_value is not None
                      and 0 < abs(r.valence) <= 1 and abs(p.emotion_value - 10 * r.valence) < 0.0001]
        print(f'Eligible historical records: {len(candidates)}', flush=True)
        if not args.apply or not candidates:
            return
        ids = [p.id for _, p in candidates]
        fields = ('initial_valence', 'comment_valence', 'current_valence', 'comment_count', 'model_version', 'updated_at')
        states = {s.post_id: {key: getattr(s, key) for key in fields} for s in
                  PostSentimentState.query.filter(PostSentimentState.post_id.in_(ids))}
        backup = ROOT / 'backups' / f'legacy-valence-{datetime.now():%Y%m%d-%H%M%S}.json'
        with backup.open('x', encoding='utf-8') as f:
            json.dump({'scores': [{'id': r.id, 'post_id': p.id, 'old': r.valence, 'new': p.emotion_value}
                                  for r, p in candidates], 'states': states}, f, default=str, indent=2)
        print(f'Backup: {backup.name}', flush=True)
        for r, p in candidates:
            r.valence = p.emotion_value
        db.session.flush()
        for post_id in set(ids):
            update_post_dynamic_sentiment(post_id, commit=False)
        db.session.commit()
        print(f'Repaired {len(candidates)} records and {len(set(ids))} dynamic states.', flush=True)


if __name__ == '__main__':
    main()

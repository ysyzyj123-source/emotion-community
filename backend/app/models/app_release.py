"""Android APK release metadata. Files live on disk; only metadata is stored here."""
from datetime import datetime

from .. import db


class AppRelease(db.Model):
    __tablename__ = "app_release"

    id = db.Column(db.Integer, primary_key=True)
    platform = db.Column(db.String(16), nullable=False, default="android")
    version_code = db.Column(db.Integer, nullable=False, unique=True)
    version_name = db.Column(db.String(32), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    sha256 = db.Column(db.String(64), nullable=False)
    size = db.Column(db.Integer, nullable=False)
    notes = db.Column(db.Text)
    force = db.Column(db.Boolean, nullable=False, default=False)
    is_latest = db.Column(db.Boolean, nullable=False, default=False)
    signer_sha256 = db.Column(db.String(64))
    created_by = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

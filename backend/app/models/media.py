from sqlalchemy.dialects.mysql import MEDIUMBLOB
from .. import db


class CommunityMedia(db.Model):
    __tablename__ = 'community_media'
    id = db.Column(db.String(32), primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id', ondelete='CASCADE'), nullable=False)
    reply_id = db.Column(db.Integer, db.ForeignKey('reply.id', ondelete='CASCADE'))
    kind = db.Column(db.String(10), nullable=False)
    status = db.Column(db.String(16), nullable=False)
    mime = db.Column(db.String(32))
    payload = db.Column(db.LargeBinary().with_variant(MEDIUMBLOB(), 'mysql'))
    position = db.Column(db.Integer, nullable=False)

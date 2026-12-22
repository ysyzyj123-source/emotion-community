"""数据模型汇总导入。"""
from .user import User, Teacher, Admin
from .teacher_application import TeacherApplication
from .post import Category, Post, Reply, Collect, PostSentimentState, PostFollow, PostReturn, PostSupport, ReplyReaction
from .analysis import SentimentResult, TopicResult, RiskRecheckRecord, ModelFeedback
from .incentive import PointRecord, Report, Feedback, Notice, Inbox, ReplyLike, RewardClaim, HelpCredit, RewardUnlock
from .warning import WarningRecord
from .app_release import AppRelease

__all__ = [
    "User", "Teacher", "Admin",
    "Category", "Post", "Reply", "Collect", "PostSentimentState",
    "SentimentResult", "TopicResult", "RiskRecheckRecord", "ModelFeedback",
    "PointRecord", "Report", "Feedback", "Notice",
    "WarningRecord", "Inbox", "ReplyLike", "RewardClaim",
    "AppRelease",
]

from datetime import datetime
from .. import db


class PointRule(db.Model):
    action = db.Column(db.String(32), primary_key=True)
    points = db.Column(db.Integer, nullable=False)


class AdminLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    admin_id = db.Column(db.Integer, nullable=False)
    action = db.Column(db.String(128), nullable=False)
    created = db.Column(db.DateTime, default=datetime.utcnow)

from .wellbeing import MoodDay, FutureLetter, AnonymousHug, WarmFavorite
from .support import SupportCase, SupportMessage, ConsultationSlot, ConsultationBooking, TeacherResponse, TeacherPresence
from .media import CommunityMedia

from .evolution import EmotionEvent, EmotionSnapshot, EmotionFeedback, EmotionEvaluation

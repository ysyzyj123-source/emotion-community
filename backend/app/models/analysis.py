"""分析结果模型：情感分析结果、话题分析结果。"""
from datetime import datetime
from .. import db


class SentimentResult(db.Model):
    """情感分析结果（主键、目标ID、目标类型、情绪倾向、紧急程度、负面评分）。"""
    __tablename__ = "sentiment_result"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    target_id = db.Column(db.Integer, nullable=False)  # 关联帖子或回复
    target_type = db.Column(db.String(16), nullable=False)  # post/reply
    sentiment = db.Column(db.String(16))  # 情感倾向：正向/负向
    emergency = db.Column(db.String(16))  # 紧急程度：正常/关注/紧急
    score = db.Column(db.Float, default=0.0)  # 负面强度评分 s
    valence = db.Column(db.Float, default=0.0)  # 情感分值 -10~+10（0中性）
    create_time = db.Column(db.DateTime, default=datetime.utcnow)


class TopicResult(db.Model):
    """话题分析结果（Fusion 分流出的板块与标签 + 证据）。"""
    __tablename__ = "topic_result"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    post_id = db.Column(db.Integer, db.ForeignKey("post.id"), nullable=False)
    topic_label = db.Column(db.String(32))  # 话题标签
    category_id = db.Column(db.Integer, db.ForeignKey("category.id"))  # 所属板块
    final_score = db.Column(db.Float)  # Fusion 最终得分
    semantic_category = db.Column(db.String(32))  # Semantic 主分类
    lda_category = db.Column(db.String(32))  # LDA 分类
    rule_category = db.Column(db.String(32))  # 业务规则分类
    uncertain = db.Column(db.Boolean, default=False)  # 是否不确定
    decision_source = db.Column(db.String(32))  # 决策来源(fusion/rule/deepseek_recheck等)
    model_version = db.Column(db.String(32))  # 模型版本(topic_fusion_v2_deepseek)
    create_time = db.Column(db.DateTime, default=datetime.utcnow)


class RiskRecheckRecord(db.Model):
    """风险复核审计记录（Risk Recheck 层：隐晦/边界高危二次复核的可解释字段）。"""
    __tablename__ = "risk_recheck_record"

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    post_id = db.Column(db.Integer, db.ForeignKey("post.id"), nullable=False, unique=True)
    bert_emergency = db.Column(db.String(16))
    bert_emergency_confidence = db.Column(db.Float)
    risk_rule_hit = db.Column(db.Boolean, default=False)
    risk_recheck_triggered = db.Column(db.Boolean, default=False)
    risk_recheck_result = db.Column(db.String(16))
    risk_recheck_confidence = db.Column(db.Float)
    final_emergency = db.Column(db.String(16))
    decision_source = db.Column(db.String(32))
    reason = db.Column(db.String(255))
    llm_evidence = db.Column(db.Text)
    create_time = db.Column(db.DateTime, default=datetime.utcnow)


class ModelFeedback(db.Model):
    """模型人工纠错反馈（人机协同学习：AI预测 → 教师判断 → 错误样本沉淀）。"""
    __tablename__ = "model_feedback"

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    post_id = db.Column(db.BigInteger, nullable=False)
    warning_id = db.Column(db.BigInteger)
    model_version = db.Column(db.String(100))
    pred_sentiment = db.Column(db.String(20))
    pred_emergency = db.Column(db.String(20))
    pred_topic = db.Column(db.String(50))
    pred_confidence = db.Column(db.Float)
    actual_sentiment = db.Column(db.String(20))
    actual_emergency = db.Column(db.String(20))
    actual_topic = db.Column(db.String(50))
    sentiment_correct = db.Column(db.Boolean)
    emergency_correct = db.Column(db.Boolean)
    topic_correct = db.Column(db.Boolean)
    reviewer_id = db.Column(db.BigInteger)
    remark = db.Column(db.Text)
    review_time = db.Column(db.DateTime, default=datetime.utcnow)

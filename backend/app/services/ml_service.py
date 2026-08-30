"""调用独立部署的模型服务（BERT 情感分析 / LDA 话题分流）。

优先级：优先调用真实模型服务；服务不可用时降级为关键词规则分析器，
保证功能链路不中断。模型服务部署后将自动切换到真实推理。
"""
import requests

from flask import current_app

from .rule_analyzer import analyze_sentiment as rule_sentiment
from .rule_analyzer import analyze_topic as rule_topic

# 模型服务请求超时（多任务推理首次加载较慢，放宽到 15s）
TIMEOUT = 15


def analyze_sentiment(text: str) -> dict:
    """情感分析，返回 {sentiment, emergency, score, valence}。"""
    url = current_app.config.get("ML_SENTIMENT_URL")
    if url:
        try:
            resp = requests.post(url, json={"text": text}, timeout=TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
            if data.get("sentiment"):
                # BERT 返回 sentiment/emergency/valence（无 score），补齐负面强度 score 0~1
                data["score"] = _valence_to_score(data.get("sentiment"), data.get("valence", 0.0))
                return data
        except Exception:
            pass  # 服务不可用，走降级
    # 降级：关键词规则
    return rule_sentiment(text)


def _valence_to_score(sentiment, valence):
    """把 -10~+10 的情感分值映射为 0~1 的负面强度 score。
    负向越强 score 越接近 1；正向/中性 score 为 0。
    """
    try:
        valence = float(valence)
    except (TypeError, ValueError):
        valence = 0.0
    if sentiment == "负向":
        return round(min(1.0, max(0.0, -valence / 10.0)), 3)
    return 0.0  # 正向/中性 score = 0


def analyze_topic(text: str) -> dict:
    """话题分流（Fusion），返回 {final_category, ...}。"""
    url = current_app.config.get("ML_TOPIC_URL")
    if url:
        try:
            resp = requests.post(url, json={"text": text}, timeout=TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
            if data.get("final_category"):
                return data
        except Exception:
            pass  # 服务不可用，走降级
    # 降级：关键词规则
    return rule_topic(text)


def analyze_reply(text: str) -> dict:
    """回复友善度分析，调用回复模型(5053)，返回 {aggression, sunshine, label}。
    服务不可用时返回 None，由调用方降级处理。
    """
    url = current_app.config.get("ML_REPLY_URL")
    if url:
        try:
            resp = requests.post(url, json={"text": text}, timeout=TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
            if "aggression" in data:
                return data
        except Exception:
            pass  # 服务不可用
    return None

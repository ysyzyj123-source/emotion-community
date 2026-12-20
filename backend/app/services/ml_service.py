"""调用独立部署的模型服务（BERT 情感分析 / LDA 话题分流）。

优先级：优先调用真实模型服务；服务不可用时降级为关键词规则分析器，
保证功能链路不中断。模型服务部署后将自动切换到真实推理。
"""
import requests
import logging

from flask import current_app

from .rule_analyzer import analyze_sentiment as rule_sentiment
from .rule_analyzer import analyze_topic as rule_topic

# 模型服务请求超时（多任务推理首次加载较慢，放宽到 60s）
TIMEOUT = 60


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


def analyze_reply(text: str, context: str = "") -> dict:
    """回复友善度分析，调用回复模型(5053)，返回 {aggression, sunshine, label}。
    服务不可用时返回 None，由调用方降级处理。
    """
    url = current_app.config.get("ML_REPLY_URL")
    if url:
        try:
            resp = requests.post(url, json={"text": text, "context": context[:512]}, timeout=TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
            if "aggression" in data:
                return data
        except Exception:
            pass  # 服务不可用
    return None


def search_posts(query: str, page=1, page_size=20, top_k=50):
    """Hybrid 搜索(5054)。服务不可用时返回空列表（前端提示搜索暂不可用）。
    返回 (items, total)。"""
    url = current_app.config.get("ML_SEARCH_URL")
    if not url:
        return [], 0
    try:
        resp = requests.post(url, json={"q": query, "top_k": top_k}, timeout=(2, 60))
        resp.raise_for_status()
        data = resp.json().get("data") or {}
        items = data.get("items") or []
        total = len(items)
        # 分页
        start = (page - 1) * page_size
        return items[start:start + page_size], total
    except Exception:
        return [], 0


def reindex_search_async(url):
    """后台线程只接收已解析 URL，不依赖 Flask 请求上下文。"""
    if not url:
        return
    try:
        response = requests.post(url, timeout=10)
        response.raise_for_status()
    except Exception:
        logging.getLogger(__name__).exception("Search index refresh failed")

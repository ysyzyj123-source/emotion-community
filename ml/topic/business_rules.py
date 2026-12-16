"""业务型板块规则（Business Intent Categories）。

注意：这些规则只输出"候选业务板块"（category/score/matched_rules），
不直接覆盖最终分类——最终决定交由 Fusion Layer。
"""
import re


# 业务板块强规则（命中即高置信候选）
BUSINESS_RULES = {
    "失物招领": {
        "strong": [
            "捡到", "遗失", "丢了", "丢失", "失物", "寻物", "招领",
        ]
    },
    "市场": {
        "strong": [
            "出售", "出一个", "转让", "求购", "闲置", "二手", "拼单", "团购",
        ]
    },
    "找搭子": {
        # 注意："一起去" 单独太宽泛（"一起去吃火锅"是生活/闲聊而非约伴），已从 strong 移除，
        # 交由语义层判断；仅保留明确约伴意图词，避免强规则误伤。
        "strong": [
            "找搭子", "求搭子", "约伴", "结伴", "有没有人一起",
        ]
    },
}


def detect_business(text: str) -> dict:
    """检测文本是否命中业务板块规则。

    返回:
      {"category": 业务板块名, "score": 0~1, "matched_rules": [...]}
      未命中返回 {"category": None, "score": 0, "matched_rules": []}
    注意：可能同时命中多个业务板块（如"丢手机想买二手"），先取最高分，
    最终仍由 Fusion Layer 决定，不直接覆盖。
    """
    best = {"category": None, "score": 0.0, "matched_rules": []}
    for cat, rules in BUSINESS_RULES.items():
        matched = [r for r in rules["strong"] if r in text]
        if matched:
            score = min(1.0, 0.5 + 0.1 * len(matched))  # 命中越多样本分越高
            if score > best["score"]:
                best = {"category": cat, "score": round(score, 2), "matched_rules": matched}
    if best["category"]:
        return best
    for category, pattern in (
        ("心理", r"心理(?:委员|健康|咨询|培训)|(?:自伤|自残|伤害自己|轻生).{0,32}(?:恢复|好转|走出来)"),
        ("学业", r"挂科|补考|挂了[一两三几]门|课程(?:作业|考试)"),
        ("生活", r"(?:室友|舍友).{0,26}(?:道别|告别).{0,26}刷门禁"
                 r"|(?:校园|宿舍|食堂|操场).{0,8}(?:散步|走走|晒太阳|小猫|流浪猫)"),
    ):
        match = re.search(pattern, text)
        if match:
            return {"category": category, "score": 0.6, "matched_rules": [match.group()]}
    return best

import re


HIGH_RISK_WORDS = [
    "自杀", "想死", "结束生命", "轻生", "割腕", "活不下去", "了结",
    "伤害自己", "跳楼", "消失", "不想活", "自残", "自我了结", "想不开",
]


def normalize_affection(text):
    return re.sub(r"想死(你们|他们|她们|你|他|她|大家)(?:了|啦)", r"特别想念\1", text)


def keyword_hit(text):
    return any(word in normalize_affection(text) for word in HIGH_RISK_WORDS)

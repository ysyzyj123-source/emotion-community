HIGH_RISK_WORDS = [
    "自杀", "想死", "结束生命", "轻生", "割腕", "活不下去", "了结",
    "伤害自己", "跳楼", "消失", "不想活", "自残", "自我了结", "想不开",
]


def keyword_hit(text):
    return any(word in text for word in HIGH_RISK_WORDS)

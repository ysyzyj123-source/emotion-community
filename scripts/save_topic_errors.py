# -*- coding: utf-8 -*-
"""沉淀 Topic 板块误判到 topic_error_samples.jsonl（标注 hard_error/boundary_case）。
不混入 sentiment model_feedback。"""
import json, os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

OUT = r'D:\毕设\代码\ml\data\models\topic_semantic_multi\topic_error_samples.jsonl'
VER = "topic_fusion_v2_deepseek"

# (text, pred_topic, actual_topic, error_type, note)
ERRORS = [
    ("新出的这个皮肤好好看，忍不住氪金了", "市场", "游戏", "hard_error", "皮肤/氪金明显是游戏话题，判市场为明确边界错误"),
    ("大家知道学校那个新开的咖啡店怎么样吗，想试试", "找搭子", "闲聊", "hard_error", "询问店铺体验应为闲聊，判找搭子偏"),
    ("最近天气变化好大，感觉昨天还在穿短袖", "生活", "闲聊", "boundary_case", "天气闲聊与生活边界模糊，判生活亦可接受"),
    ("有没有人知道学校什么时候放寒假，想提前订票", "求助", "闲聊", "boundary_case", "问放假时间偏信息询问，判求助/闲聊均可"),
    ("宿舍楼下的小猫又来了，好可爱", "失物招领", "生活", "boundary_case", "宿舍/小猫应归生活，判失物招领为边界误判"),
]

with open(OUT, "w", encoding="utf-8") as f:
    for text, pred, actual, etype, note in ERRORS:
        f.write(json.dumps({
            "text": text, "pred_topic": pred, "actual_topic": actual,
            "error_type": etype, "note": note,
            "model_version": VER, "source": "smoke_test_v3_60",
        }, ensure_ascii=False) + "\n")
print(f"已保存 {len(ERRORS)} 条 Topic 错误样本到 {OUT}")
print("hard_error:", sum(1 for e in ERRORS if e[3]=="hard_error"), "| boundary_case:", sum(1 for e in ERRORS if e[3]=="boundary_case"))

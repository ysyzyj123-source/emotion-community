# -*- coding: utf-8 -*-
"""Human Dataset Label Audit 修正：按业务意图规范修正真正冲突的边界样本。
交易意图→市场、找队友→找搭子。补全 secondary/boundary/remark。"""
import json, sys, io, os, copy
from collections import Counter
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

BASE = r'D:\毕设\代码\ml\sentiment\人工训练数据'
# 备份目录
BAK = r'D:\毕设\代码\ml\sentiment\人工训练数据\backup_pre_audit'
os.makedirs(BAK, exist_ok=True)

# 修正规则：(文本精确匹配, 新primary, 新secondary, remark)
FIX = [
    # --- 交易意图 → 市场 ---
    ("这个账号我已经不玩了，准备转让，重点是交易", "市场", "游戏", "对象属于游戏，但主要意图为出售/转让，按业务意图优先标市场"),
    ("我想收一个游戏账号，这条主要是交易需求", "市场", "游戏", "对象属于游戏，但主要意图为求购/交易，按业务意图优先标市场"),
    ("我准备卖掉不用的游戏主机，这条核心是市场交易", "市场", "游戏", "对象属于游戏，但主要意图为出售/交易，按业务意图优先标市场"),
    ("准备出一个不用的游戏账号", "市场", "游戏", "对象属于游戏账号，但主要意图为出售，按业务意图优先标市场"),
    # --- 找队友 → 找搭子 ---
    ("我想约几个人周末一起玩这个游戏，重点是找搭子", "找搭子", "游戏", "内容涉及游戏，但主要意图是寻找共同参与者，按业务意图优先标找搭子"),
    ("想问问有没有人一起打比赛，重点是组队", "找搭子", "游戏", "内容涉及游戏比赛，但主要意图是组队参与，按业务意图优先标找搭子"),
    ("我想找固定队一起冲分，这条应该算找搭子", "找搭子", "游戏", "内容涉及游戏冲分，但主要意图是寻找固定队友，按业务意图优先标找搭子"),
    ("我想找两个固定队友一起冲分", "找搭子", "游戏", "内容涉及游戏，但主要意图是寻找固定队友，按业务意图优先标找搭子"),
    ("今晚有人一起打副本吗", "找搭子", "游戏", "内容涉及游戏副本，但主要意图是寻找一起参与的人，按业务意图优先标找搭子"),
    ("我准备找人周末一起玩合作模式", "找搭子", "游戏", "内容涉及游戏合作模式，但主要意图是寻找一起玩的人，按业务意图优先标找搭子"),
]

files = {
    'topic_human_train.jsonl': 0,
    'topic_human_dev.jsonl': 0,
    'topic_gold_test.jsonl': 0,
}
applied = 0
flow = Counter()  # 类别流向

for fname in files:
    path = os.path.join(BASE, fname)
    rows = [json.loads(l) for l in open(path, encoding='utf-8') if l.strip()]
    # 备份
    with open(os.path.join(BAK, fname), 'w', encoding='utf-8') as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    changed = 0
    for r in rows:
        text = r["text"]
        for fix_text, new_prim, new_sec, remark in FIX:
            if text == fix_text:
                old_prim = r.get("primary_category")
                r["primary_category"] = new_prim
                r["secondary_category"] = new_sec
                r["boundary"] = True
                r["confidence"] = "high"
                r["remark"] = remark
                flow[f"{old_prim}→{new_prim}"] += 1
                changed += 1
                applied += 1
    files[fname] = changed
    with open(path, 'w', encoding='utf-8') as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

print("=== 修正完成 ===")
print(f"总修正 {applied} 条")
for fname, n in files.items():
    print(f"  {fname}: 修正 {n} 条")
print("\n类别流向:")
for k, v in flow.items():
    print(f"  {k}: {v}")

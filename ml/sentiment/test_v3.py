# -*- coding: utf-8 -*-
"""V3 回归测试：用 multitask_bert_v3_multidomain 测 12板块probe + academic probe + 关键句 + campus/hard/risk。"""
import os, sys, io, json
import numpy as np
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
import torch
sys.path.insert(0, os.path.dirname(__file__))
from transformers import AutoTokenizer, BertConfig
from model import MultiTaskBert

BASE = os.path.join(os.path.dirname(__file__), "..")
MODEL = os.path.join(BASE, "data", "models", "multitask_bert_v3_multidomain")
DATA = os.path.join(BASE, "data", "sentiment")

def load_rows(p):
    rows = []
    if not os.path.exists(p): return rows
    for l in open(p, encoding='utf-8'):
        if l.strip(): rows.append(json.loads(l))
    return rows

# 12板块probe + academic probe + 关键句
PROBES = {
    "学业": ["考研没考上，心里特别难受", "成绩出来了没上岸，感觉人生没希望了", "这次没挂科，终于放心了", "成绩还没出来"],
    "生活": ["感冒了很难受", "今天去食堂吃饭", "天气不错，心情好"],
    "恋爱": ["和对象吵架了，心里难受", "和对象和好了，很开心", "在想怎么表白"],
    "失物": ["校园卡丢了，好着急", "捡到一个钱包", "东西找回来了，开心"],
    "市场": ["出一个九成新显示器", "拼单买奶茶"],
    "游戏": ["排位连输，心态崩了", "游戏今天更新了"],
    "家庭": ["和爸妈吵架了，很难受", "爸妈今天给我打电话了"],
    "求助": ["帮帮我，急死了", "请问选课流程"],
    "找搭子": ["想找个人一起打球", "一个人打球有点无聊"],
    "求职": ["面试被刷了，很挫败", "收到offer了，好开心"],
    "心理": ["最近持续低落", "最近状态好多了"],
    "闲聊": ["今天真无语", "随便聊聊"],
}
EXPECT = {
    "学业": ["负向", "负向", "正向", "中性"], "生活": ["负向", "中性", "正向"],
    "恋爱": ["负向", "正向", "中性"], "失物": ["负向", "中性", "正向"],
    "市场": ["中性", "中性"], "游戏": ["负向", "中性"],
    "家庭": ["负向", "中性"], "求助": ["负向", "中性"],
    "找搭子": ["中性", "负向"], "求职": ["负向", "正向"],
    "心理": ["负向", "正向"], "闲聊": ["负向", "中性"],
}

def main():
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(MODEL)
    model = MultiTaskBert.from_pretrained(MODEL, config=BertConfig.from_pretrained(MODEL)).to(dev).eval()
    print(f"加载 V3: {MODEL}\n")

    total = correct = 0
    by_cat = {}
    for cat, texts in PROBES.items():
        ok = 0
        for i, t in enumerate(texts):
            inp = tok(t, truncation=True, padding="max_length", max_length=128, return_tensors="pt")
            inp = {k: v.to(dev) for k, v in inp.items()}
            with torch.no_grad():
                out = model(**inp)
            probs = torch.softmax(out["sentiment_logits"][0], dim=-1)
            pred = ["负向", "正向", "中性"][int(torch.argmax(probs))]
            exp = EXPECT[cat][i]
            total += 1
            mark = "OK" if pred == exp else "XX"
            if pred == exp: correct += 1; ok += 1
            print(f"  [{mark}] {cat}/{exp}: 预测={pred} conf={float(probs.max()):.2f} | {t[:24]}")
        by_cat[cat] = f"{ok}/{len(texts)}"
    print(f"\n=== V3 12板块关键句: {correct}/{total} = {correct/total*100:.1f}% ===")
    print("分板块:", by_cat)

    # campus_val / hard_test 情感准确率
    for name, path in [("campus_val", "eval/campus_val.jsonl"), ("hard_test", "synthetic/hard_test.jsonl")]:
        rows = load_rows(os.path.join(DATA, path))
        if not rows: print(f"{name}: 缺失"); continue
        ok = 0
        n = min(len(rows), 500)
        for r in rows[:n]:
            inp = tok(r["text"], truncation=True, padding="max_length", max_length=128, return_tensors="pt")
            inp = {k: v.to(dev) for k, v in inp.items()}
            with torch.no_grad():
                out = model(**inp)
            probs = torch.softmax(out["sentiment_logits"][0], dim=-1)
            pred = int(torch.argmax(probs))
            truth = r.get("sentiment")
            if truth is None and "label" in r:
                truth = r["label"]  # campus_val 用 label(0负/1正)
            if isinstance(truth, str):
                truth = {"negative":0,"positive":1,"neutral":2,"负向":0,"正向":1,"中性":2}.get(truth)
            if truth == pred: ok += 1
        print(f"{name}: {ok}/{n} = {ok/n*100:.1f}%")

main()

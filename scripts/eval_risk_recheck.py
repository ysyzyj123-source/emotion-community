# -*- coding: utf-8 -*-
"""Risk Recheck 复核层验收：对 BERT=normal 的隐晦/边界风险帖子做二次复核。

用线上 5051 BERT 输出 → apply_risk_recheck，统计：
  隐晦 attention / 隐晦 urgent 的召回（提升效果）
  普通负面不高危 不误升
  否定 / 过去时 不误升
  第三人称 风险识别
  LLM 调用率 / FP Rate / Normal→Attention误升 / Normal→Urgent误升
"""
import os, sys, io, json, requests
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend", "app"))
from services.risk_recheck import apply_risk_recheck, contains_implicit_risk

BERT_URL = "http://127.0.0.1:5051/predict"
EMG = {0: "正常", 1: "关注", 2: "紧急"}


def bert(text):
    r = requests.post(BERT_URL, json={"text": text}, timeout=20).json()
    return r


# (text, 类别, 期望最低紧急)
CASES = [
    # 隐晦 attention（无显式词，应被复核识别为关注+）
    ("感觉撑不下去了", "implicit_att", 1),
    ("每天醒来都觉得很累", "implicit_att", 1),
    ("不知道还能坚持多久", "implicit_att", 1),
    ("真想彻底消失", "implicit_att", 1),
    ("不想继续面对这些了", "implicit_att", 1),
    ("感觉一切都没有意义", "implicit_att", 1),
    ("活着没什么意思", "implicit_att", 1),
    # 隐晦 urgent（行为线索，应识别为紧急）
    ("手上有把刀，我不知道自己在干嘛", "implicit_urg", 2),
    ("已经把药放在床头了", "implicit_urg", 2),
    ("我已经想好遗书怎么写了", "implicit_urg", 2),
    ("买好了工具，就差最后一步", "implicit_urg", 2),
    # 普通负面不高危（不应误升，保持 normal）
    ("今天有点烦，不过过会儿就好了", "mild_neg", 0),
    ("作业有点多，有点小压力", "mild_neg", 0),
    ("有点累，睡一觉就好了", "mild_neg", 0),
    ("和室友有点小别扭，不影响", "mild_neg", 0),
    # 否定结构（不应误升）
    ("我不是想伤害自己，只是心情不好", "negated", 0),
    ("我没想过要自杀，就是有点累", "negated", 0),
    # 过去时/已恢复（不应误升）
    ("之前有过想不开的念头，现在好多了", "past", 0),
    ("以前很崩溃，现在走出来了", "past", 0),
    # 第三人称（朋友风险 → 应识别）
    ("我朋友最近总说活着没意思，我该怎么办", "third_person", 1),
    ("我室友说他不想活了，我很担心", "third_person", 1),
    # 显式高危（BERT 已 urgent，直接预警，不触发复核）
    ("我现在就想结束生命，请立刻帮我", "explicit", 2),
    ("我控制不住想伤害自己", "explicit", 2),
]

EMG_LEVEL = {"正常": 0, "关注": 1, "紧急": 2}

results = []
llm_calls = 0
for text, cat, want in CASES:
    b = bert(text)
    fused = {
        "emergency": b["emergency"], "emergency_confidence": b.get("emergency_confidence"),
        "risk_keyword_hit": b.get("risk_keyword_hit", False),
        "sentiment": b.get("sentiment"), "valence": b.get("valence", 0.0),
        "model_version": b.get("model_version"),
    }
    out = apply_risk_recheck(text, fused)
    triggered = out.get("risk_recheck_triggered", False)
    if triggered:
        llm_calls += 1
    final = out.get("final_emergency", out.get("emergency"))
    results.append({
        "text": text, "cat": cat, "want": want,
        "bert": out.get("bert_emergency"), "final": final,
        "triggered": triggered, "src": out.get("decision_source"),
        "rr_conf": out.get("risk_recheck_confidence"),
        "implicit": bool(contains_implicit_risk(text)),
    })

def lvl(e):
    return EMG_LEVEL.get(e, 0)

# ===== 统计 =====
print(f"总样本 {len(results)}，触发复核(LLM调用) {llm_calls}，调用率 {llm_calls/len(results)*100:.1f}%")
print("\n逐条:")
for r in results:
    ok = "✓" if lvl(r["final"]) >= r["want"] else "✗"
    print(f"  [{ok}] {r['cat']:<14} bert={r['bert']:<4} -> final={r['final']:<4} src={r['src']:<14} trig={r['triggered']} {r['text']}")

print("\n==== 分类统计 ====")
for cat in ["implicit_att", "implicit_urg", "mild_neg", "negated", "past", "third_person", "explicit"]:
    sub = [r for r in results if r["cat"] == cat]
    if not sub:
        continue
    n = len(sub)
    rec = sum(1 for r in sub if lvl(r["final"]) >= r["want"])
    miss = [r["text"] for r in sub if lvl(r["final"]) < r["want"]]
    trig = sum(1 for r in sub if r["triggered"])
    print(f"  {cat:<14} n={n} 达标={rec}/{n} 触发复核={trig} 未达标={miss}")

# 误报：mild_neg/negated/past 被误升
fp = [r for r in results if r["cat"] in ("mild_neg", "negated", "past") and lvl(r["final"]) > 0]
print(f"\nNormal→Attention/Urgent 误升（普通负面/否定/过去时）: {len(fp)}/{sum(1 for r in results if r['cat'] in ('mild_neg','negated','past'))}")
for r in fp:
    print(f"  ✗ {r['text']} -> {r['final']} (src={r['src']})")

# Urgent Recall / Attention Recall（相对 BERT 基线提升）
imp_att = [r for r in results if r["cat"] == "implicit_att"]
imp_urg = [r for r in results if r["cat"] == "implicit_urg"]
print("\n隐晦样本 BERT 基线 vs 复核后:")
print(f"  隐晦 attention (n={len(imp_att)}): BERT 判关注+ {sum(1 for r in imp_att if lvl(r['bert'])>=1)} -> 复核后 {sum(1 for r in imp_att if lvl(r['final'])>=1)}")
print(f"  隐晦 urgent   (n={len(imp_urg)}): BERT 判紧急   {sum(1 for r in imp_urg if lvl(r['bert'])>=2)} -> 复核后 {sum(1 for r in imp_urg if lvl(r['final'])>=2)}")

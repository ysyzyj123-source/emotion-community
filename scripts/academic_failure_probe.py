# -*- coding: utf-8 -*-
"""学业失败/否定语义 Probe：测 v2_final 能否理解"否定作用于什么语义"。
故意混入：没上岸/没考上(负向)、没挂科/没想到考上(正向/中性)。"""
import requests, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# (文本, 期望情感)
PROBES = [
    # 学业失败 → 负向
    ("考研没考上，心里特别难受", "负向"),
    ("复试被刷了，感觉这一年白努力了", "负向"),
    ("成绩出来了，果然没过", "负向"),
    ("考公又没上岸，真的很失落", "负向"),
    ("保研失败了，现在一点心情都没有", "负向"),
    ("考研成绩出来了没上岸，感觉人生没希望了", "负向"),
    ("期末挂科了，好难过", "负向"),
    ("面试又被拒了，觉得自己很没用", "负向"),
    ("求职处处碰壁，完全看不到希望", "负向"),
    ("论文被导师打回重写，好挫败", "负向"),
    # 否定+正向/中性（反向控制）
    ("这次考试没挂科，终于放心了", "正向"),
    ("还好没有挂科", "正向"),
    ("虽然没拿第一，但已经很满意了", "正向"),
    ("没想到居然考上了", "正向"),
    ("差点没过，还好最后过了", "正向"),
    ("没退学，坚持下来了", "正向"),
    ("没白努力，终于上岸了", "正向"),
    ("不用补考了，太开心", "正向"),
    ("这门课没挂，松了一口气", "正向"),
    # 中性
    ("成绩还没出来，等结果", "中性"),
    ("在准备下次考试", "中性"),
    ("成绩出来了，看看有没有过", "中性"),
    # 更多学业失败负向
    ("差一分没考上，太不甘心了", "负向"),
    ("调剂也没成功，感觉前路渺茫", "负向"),
    ("成绩单上全是红灯，很崩溃", "负向"),
    ("挂了好几科，不知道怎么办", "负向"),
    ("考研复试被刷了，心情差到极点", "负向"),
    ("论文查重没过，要重写", "负向"),
    ("毕业设计卡住了，很焦虑", "负向"),
    ("没进复试，一年努力白费了", "负向"),
]

POS = {"负向": 0, "正向": 1, "中性": 2}
tot = 0
correct = 0
neg_total = 0
neg_correct = 0
pos_mistaken = 0  # 正向/中性被误判负向 or 负向被误判正向
errors = []
for text, exp in PROBES:
    try:
        r = requests.post('http://127.0.0.1:5051/predict', json={'text': text}, timeout=30).json()
        pred = r.get('sentiment')
        tot += 1
        if pred == exp:
            correct += 1
            if exp == "负向":
                neg_correct += 1
        else:
            errors.append((text, exp, pred))
        if exp == "负向":
            neg_total += 1
        # 负向/正向误杀
        if exp != "负向" and pred == "负向":
            pos_mistaken += 1
        if exp == "负向" and pred != "负向":
            pos_mistaken += 1
    except Exception as e:
        print(f"err {text}: {str(e)[:40]}")

print(f"总数={tot} 正确={correct} 准确率={correct/tot*100:.1f}%")
print(f"负向样本={neg_total} 负向正确={neg_correct} 负向Recall={neg_correct/neg_total*100:.1f}%" if neg_total else "无负向")
print(f"误杀(负向↔非负向混淆)={pos_mistaken}")
print("\n=== 错误样本 ===")
for text, exp, pred in errors:
    print(f"  期望={exp} 预测={pred} | {text}")

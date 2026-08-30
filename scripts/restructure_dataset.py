# -*- coding: utf-8 -*-
"""第4步：重构 ml/data/sentiment 目录。
新语料 copy 到 synthetic/risk（保留 scripts 备份）。
旧文件 move 到 real/eval/corrections/legacy。
不删除任何原始数据。
"""
import os, shutil, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

BASE = r'D:\毕设\代码\ml\data\sentiment'
GEN = r'D:\毕设\代码\scripts\empathia_generated'

def ensure(d):
    os.makedirs(d, exist_ok=True)

def copy_file(src, dst):
    if os.path.exists(src):
        shutil.copy2(src, dst)
        print(f"COPY  {os.path.relpath(src, BASE)} -> {os.path.relpath(dst, BASE)}")

def move_file(src, dst):
    if os.path.exists(src):
        shutil.move(src, dst)
        print(f"MOVE  {os.path.relpath(src, BASE)} -> {os.path.relpath(dst, BASE)}")

# 0) 建目录
for d in ['real', 'eval', 'synthetic', 'risk', 'corrections', 'legacy']:
    ensure(os.path.join(BASE, d))

# 1) synthetic: 复制新生成主数据
main = os.path.join(GEN, 'main_corpus')
sync_dir = os.path.join(BASE, 'synthetic')
for f in ['train.jsonl', 'val.jsonl', 'test.jsonl', 'hard_test.jsonl']:
    copy_file(os.path.join(main, f), os.path.join(sync_dir, f))

# 2) risk: 复制新生成风险数据
risk = os.path.join(GEN, 'risk_corpus')
risk_dir = os.path.join(BASE, 'risk')
for f in ['risk_train.jsonl', 'risk_val.jsonl', 'risk_test.jsonl', 'risk_hard_test.jsonl']:
    copy_file(os.path.join(risk, f), os.path.join(risk_dir, f))

# 3) real: 移动 真实数据
move_file(os.path.join(BASE, 'cpsdd_train.jsonl'), os.path.join(BASE, 'real', 'cpsdd_train.jsonl'))
move_file(os.path.join(BASE, 'campus_train.jsonl'), os.path.join(BASE, 'real', 'campus_train.jsonl'))

# 4) eval: 移动 验证集
move_file(os.path.join(BASE, 'campus_val.jsonl'), os.path.join(BASE, 'eval', 'campus_val.jsonl'))

# 5) corrections: 移动 纠错库
move_file(os.path.join(BASE, 'llm_corrections.jsonl'), os.path.join(BASE, 'corrections', 'llm_corrections.jsonl'))

# 6) legacy: 移动 旧训练数据(改名)
legacy = os.path.join(BASE, 'legacy')
move_file(os.path.join(BASE, 'multitask_train.jsonl'), os.path.join(legacy, 'multitask_train_old.jsonl'))
move_file(os.path.join(BASE, 'multitask_val.jsonl'), os.path.join(legacy, 'multitask_val.jsonl'))
# processed 整体进 legacy
if os.path.exists(os.path.join(BASE, 'processed')):
    shutil.move(os.path.join(BASE, 'processed'), os.path.join(legacy, 'processed'))
    print("MOVE  processed -> legacy/processed")

print("\n=== 重构后 ml/data/sentiment 结构 ===")
for root, dirs, files in os.walk(BASE):
    rel = root.replace(BASE, 'sentiment') or 'sentiment'
    for f in sorted(files):
        n = sum(1 for l in open(os.path.join(root, f), encoding='utf-8') if l.strip()) if f.endswith('.jsonl') else ''
        print(f"  {rel}/{f}  {n}条")

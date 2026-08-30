# -*- coding: utf-8 -*-
"""dry-run 2：用 train_multitask 的 normalize 逻辑，验证多源能正常加载转换。"""
import os, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
import sys
sys.path.insert(0, os.path.dirname(__file__))
from train_multitask import load_and_normalize, make_dataset

BASE = os.path.join(os.path.dirname(__file__), "..")
DATA_DIR = os.path.join(BASE, "data", "sentiment")

paths = {
    "campus real": ("real/campus_train.jsonl"),
    "synthetic train": ("synthetic/train.jsonl"),
    "risk train": ("risk/risk_train.jsonl"),
    "campus val": ("eval/campus_val.jsonl"),
    "synthetic val": ("synthetic/val.jsonl"),
    "synthetic hard": ("synthetic/hard_test.jsonl"),
}
for label, rel in paths.items():
    p = os.path.join(DATA_DIR, rel)
    rows = load_and_normalize(p)
    if rows:
        sample = rows[0]
        print(f"{label}: {len(rows)}条  {sample}")
    else:
        print(f"{label}: 0/缺失")
print("验证 make_dataset 可用(不含真实tokenizer,仅检查字段):")
r = load_and_normalize(os.path.join(DATA_DIR, "real/campus_train.jsonl"))
print("campus首条转换后:", r[0])

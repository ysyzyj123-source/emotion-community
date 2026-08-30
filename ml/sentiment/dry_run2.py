# -*- coding: utf-8 -*-
"""dry-run2：验证两阶段脚本的数据加载 + 造数据集（不训练）。"""
import os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, os.path.dirname(__file__))
from train_multitask import load_norm, make_dataset, BASE, DATA_DIR
from transformers import AutoTokenizer

tok = AutoTokenizer.from_pretrained("bert-base-chinese")
campus = load_norm(os.path.join(DATA_DIR, "real", "campus_train.jsonl"))
syn = load_norm(os.path.join(DATA_DIR, "synthetic", "train.jsonl"))
risk = load_norm(os.path.join(DATA_DIR, "risk", "risk_train.jsonl"))
print(f"campus={len(campus)} syn={len(syn)} risk={len(risk)}")
ds = make_dataset(campus + syn[:1000] + risk[:100], tok)
print("make_dataset OK. 首条 labels/emg/valence:",
      ds[0]['labels'], ds[0]['emergency_labels'], ds[0]['valence_labels'])
print("dry-run 通过")

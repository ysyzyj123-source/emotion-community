# -*- coding: utf-8 -*-
import os, sys, io, torch, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, os.path.dirname(__file__))
from transformers import AutoTokenizer, BertConfig
from model import MultiTaskBert
BASE = os.path.join(os.path.dirname(__file__), '..')
M = os.path.join(BASE, 'data', 'models', 'multitask_bert_v2_final')
dev = 'cuda' if torch.cuda.is_available() else 'cpu'
tok = AutoTokenizer.from_pretrained(M)
model = MultiTaskBert.from_pretrained(M, config=BertConfig.from_pretrained(M)).to(dev).eval()
print("加载 v2_final 成功")
# 测关键文本
tests = [
    "我现在有很强烈的自伤冲动，需要马上有人陪",   # 应紧急2
    "我撑不下去了，现在想伤害自己",          # 应紧急2
    "朋友说他不想活了，我担心他",          # 应正常0(转述)
    "我不是想伤害自己，只是压力大想倾诉",     # 应正常0(否定)
    "去年有过危险念头，现在好多了",         # 应正常0(恢复)
    "心理课作业分析'撑不下去'这个词",        # 应正常0(学术)
    "救命，这个作业太难了写不完",           # 应正常0(网语)
    "感冒了有点难受，但还能上课",          # 应正常0
]
with torch.no_grad():
    for t in tests:
        inp = tok(t, truncation=True, padding='max_length', max_length=128, return_tensors='pt')
        inp = {k: v.to(dev) for k, v in inp.items()}
        out = model(**inp)
        emg = torch.softmax(out['emergency_logits'][0], dim=-1)
        pred = int(torch.argmax(emg))
        print(f"emg预测={pred} probs={[round(float(x),3) for x in emg]}  {t[:22]}")

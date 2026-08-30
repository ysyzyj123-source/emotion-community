"""两阶段多任务 BERT 训练（Stage1 主训练 + Stage2 risk 强化）。

Stage 1: bert-base-chinese -> campus(523) + synthetic V2.1(30000*0.7)  lr=2e-5 epoch=4 w=(1.0,1.0,0.3) 选best
Stage 2: 加载 Stage1 best -> risk(1680) + normal replay(2:1)  lr=5e-6 epoch=2 w=(0.3,2.0,0.15)

输出: data/models/multitask_bert_v2/
"""
import os
import json
import copy
import torch
from transformers import (BertConfig, AutoTokenizer, Trainer, TrainingArguments)
from datasets import Dataset

from model import MultiTaskBert

BASE = os.path.join(os.path.dirname(__file__), "..")
DATA_DIR = os.path.join(BASE, "data", "sentiment")
OUT_DIR = os.path.join(BASE, "data", "models", "multitask_bert_v2")
MODEL_NAME = "bert-base-chinese"
MAX_LEN = 128

_EMG_MAP = {"正常": 0, "关注": 1, "紧急": 2, "normal": 0, "attention": 1, "urgent": 2}


def load_jsonl(path):
    rows = []
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def normalize_row(r):
    text = r.get("text", "")
    if "sentiment" in r and r.get("sentiment") is not None:
        sentiment = int(r["sentiment"])
    elif "label" in r:
        sentiment = int(r["label"])
    else:
        sentiment = 2
    emg = r.get("emergency")
    emergency = _EMG_MAP.get(emg, 0) if isinstance(emg, str) else (int(emg) if emg is not None else 0)
    valence = r.get("valence")
    if valence is None:
        valence = 5.0 if sentiment == 1 else (-5.0 if sentiment == 0 else 0.0)
    return {"text": text, "sentiment": sentiment, "emergency": emergency, "valence": float(valence)}


def load_norm(path):
    return [normalize_row(r) for r in load_jsonl(path) if r.get("text")]


def make_dataset(rows, tokenizer):
    ds = Dataset.from_list(rows)
    ds = ds.map(lambda x: tokenizer(x["text"], truncation=True,
                                    padding="max_length", max_length=MAX_LEN), batched=True)
    ds = ds.map(lambda x: {
        "labels": x["sentiment"],
        "emergency_labels": x["emergency"],
        "valence_labels": x["valence"],
    })
    ds.set_format("torch", columns=["input_ids", "attention_mask",
                                    "labels", "emergency_labels", "valence_labels"])
    return ds


# 自定义 Trainer：把 loss 权重传给 model.forward
class MultiTaskTrainer(Trainer):
    def __init__(self, w_sent=1.0, w_emg=1.0, w_val=0.5, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.w_sent = w_sent
        self.w_emg = w_emg
        self.w_val = w_val

    def compute_loss(self, model, inputs, num_items_in_batch=None, return_outputs=False):
        labels = inputs.pop("labels", None)
        emergency_labels = inputs.pop("emergency_labels", None)
        valence_labels = inputs.pop("valence_labels", None)
        outputs = model(**inputs, labels=labels, emergency_labels=emergency_labels,
                        valence_labels=valence_labels,
                        w_sent=self.w_sent, w_emg=self.w_emg, w_val=self.w_val)
        loss = outputs["loss"]
        return (loss, outputs) if return_outputs else loss


def main():
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    # 每次从基础 BERT 重新初始化（不加载旧 checkpoint）
    config = BertConfig.from_pretrained(MODEL_NAME)
    model = MultiTaskBert.from_pretrained(MODEL_NAME, config=config)

    # ---- 数据 ----
    campus = load_norm(os.path.join(DATA_DIR, "real", "campus_train.jsonl"))
    syn = load_norm(os.path.join(DATA_DIR, "synthetic", "train.jsonl"))
    risk = load_norm(os.path.join(DATA_DIR, "risk", "risk_train.jsonl"))
    evalc = load_norm(os.path.join(DATA_DIR, "eval", "campus_val.jsonl"))
    synval = load_norm(os.path.join(DATA_DIR, "synthetic", "val.jsonl"))
    hard = load_norm(os.path.join(DATA_DIR, "synthetic", "hard_test.jsonl"))
    print(f"campus={len(campus)} synthetic={len(syn)} risk={len(risk)}")
    print(f"val: campus_val={len(evalc)} syn_val={len(synval)} hard={len(hard)}")

    # Stage1 训练数据：campus + synthetic*0.7
    SYN_WEIGHT = 0.7
    stage1_rows = campus + syn[:int(len(syn) * SYN_WEIGHT)]
    train1 = make_dataset(stage1_rows, tokenizer)
    val_rows = evalc + synval + hard
    val1 = make_dataset(val_rows, tokenizer)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)

    os.makedirs(OUT_DIR, exist_ok=True)
    # 清理旧 checkpoint 目录，避免续训
    ckpt_dir = os.path.join(OUT_DIR, "checkpoints")
    if os.path.exists(ckpt_dir):
        import shutil
        shutil.rmtree(ckpt_dir)
        print("已清空旧 checkpoint 目录")

    # ---- Stage 1 ----
    print("===== Stage 1: campus + synthetic V2.1 =====")
    args1 = TrainingArguments(
        output_dir=ckpt_dir,
        num_train_epochs=4,
        per_device_train_batch_size=16,
        per_device_eval_batch_size=16,
        learning_rate=2e-5,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        logging_steps=50,
        report_to=[],
    )
    trainer1 = MultiTaskTrainer(model=model, args=args1,
                                train_dataset=train1, eval_dataset=val1,
                                w_sent=1.0, w_emg=1.0, w_val=0.3)
    trainer1.train()
    # 保存 Stage1 best
    stage1_best = os.path.join(OUT_DIR, "stage1_best")
    os.makedirs(stage1_best, exist_ok=True)
    trainer1.model.save_pretrained(stage1_best)
    tokenizer.save_pretrained(stage1_best)
    print("Stage1 best 已保存到", stage1_best)

    # ---- Stage 2: 加载 Stage1 best + risk + normal replay ----
    print("===== Stage 2: risk 强化 + normal replay(2:1) =====")
    config2 = BertConfig.from_pretrained(stage1_best)
    model2 = MultiTaskBert.from_pretrained(stage1_best, config=config2)
    model2.to(device)

    # risk : normal_main = 2 : 1 （replay 防灾难性遗忘；replay 固定约1000条）
    import random
    random.seed(7)
    NORM_REPLAY = min(1000, len(syn))        # 固定约1000条普通主语料
    norm_replay = random.sample(syn, NORM_REPLAY)
    stage2_rows = risk * 2 + norm_replay     # 2份risk(约3360) + 1份replay(约1000) ≈ 4360
    train2 = make_dataset(stage2_rows, tokenizer)
    print(f"Stage2: risk={len(risk)*2} replay={len(norm_replay)} total={len(stage2_rows)}")

    args2 = TrainingArguments(
        output_dir=os.path.join(OUT_DIR, "checkpoints_s2"),
        num_train_epochs=2,
        per_device_train_batch_size=16,
        per_device_eval_batch_size=16,
        learning_rate=5e-6,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        logging_steps=50,
        report_to=[],
    )
    trainer2 = MultiTaskTrainer(model=model2, args=args2,
                                train_dataset=train2, eval_dataset=val1,
                                w_sent=0.3, w_emg=2.0, w_val=0.15)
    trainer2.train()

    # ---- 最终保存 multitask_bert_v2 ----
    model2.save_pretrained(OUT_DIR)
    tokenizer.save_pretrained(OUT_DIR)
    print("最终模型已保存到", OUT_DIR)


if __name__ == "__main__":
    main()

"""回复友善度 BERT 训练脚本（攻击值 + 阳光值，双头回归）。

用法：
    .venv\\Scripts\\python.exe reply\\train_reply.py

模型：bert-base-chinese + ReplyBert
数据：data/reply/reply_{train,val}.jsonl（text, aggression, sunshine, label）
"""
import os
import json

import torch
from transformers import BertConfig, Trainer, TrainingArguments
from datasets import Dataset
from transformers import AutoTokenizer

from model import ReplyBert

BASE = os.path.join(os.path.dirname(__file__), "..")
DATA_DIR = os.path.join(BASE, "data", "reply")
OUT_DIR = os.path.join(BASE, "data", "models", "reply_bert")
MODEL_NAME = "bert-base-chinese"
MAX_LEN = 128


def load_jsonl(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def make_dataset(rows, tokenizer):
    ds = Dataset.from_list(rows)
    ds = ds.map(lambda x: tokenizer(x["text"], truncation=True,
                                    padding="max_length", max_length=MAX_LEN), batched=True)
    ds = ds.map(lambda x: {
        "aggression_labels": x["aggression"],
        "sunshine_labels": x["sunshine"],
    })
    ds.set_format("torch", columns=["input_ids", "attention_mask",
                                    "aggression_labels", "sunshine_labels"])
    return ds


def main():
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    config = BertConfig.from_pretrained(MODEL_NAME)
    model = ReplyBert.from_pretrained(MODEL_NAME, config=config)

    train_rows = load_jsonl(os.path.join(DATA_DIR, "reply_train.jsonl"))
    val_rows = load_jsonl(os.path.join(DATA_DIR, "reply_val.jsonl"))
    train = make_dataset(train_rows, tokenizer)
    val = make_dataset(val_rows, tokenizer)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)
    print(f"设备: {device}, 回复友善度训练: 攻击值/阳光值 (训练 {len(train_rows)}, 验证 {len(val_rows)})")

    os.makedirs(OUT_DIR, exist_ok=True)
    args = TrainingArguments(
        output_dir=os.path.join(OUT_DIR, "checkpoints"),
        num_train_epochs=3,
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

    trainer = Trainer(
        model=model, args=args,
        train_dataset=train, eval_dataset=val,
    )
    trainer.train()

    print("=== 回复模型验证 ===")
    eval_metrics = trainer.evaluate()
    for k, v in eval_metrics.items():
        if isinstance(v, float):
            print(f"  {k}: {v:.4f}")

    model.save_pretrained(OUT_DIR)
    tokenizer.save_pretrained(OUT_DIR)
    print(f"回复友善度模型已保存到 {OUT_DIR}")


if __name__ == "__main__":
    main()

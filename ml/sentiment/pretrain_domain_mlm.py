"""阶段A：CPSDD 领域 MLM 继续预训练。

只使用 cpsdd_train.jsonl 的 text 做 Masked Language Modeling（不读 sentiment 标签）。
输出领域模型：data/models/empathia_domain_bert/

用法：
    .venv\\Scripts\\python.exe sentiment\\pretrain_domain_mlm.py
"""
import os
import json

import torch
from transformers import (BertForMaskedLM, AutoTokenizer, Trainer,
                          TrainingArguments, DataCollatorForLanguageModeling)
from datasets import Dataset

BASE = os.path.join(os.path.dirname(__file__), "..")
CPSDD = os.path.join(BASE, "data", "sentiment", "real", "cpsdd_train.jsonl")
OUT_DIR = os.path.join(BASE, "data", "models", "empathia_domain_bert")
MODEL_NAME = "bert-base-chinese"


def load_texts(path):
    texts = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                row = json.loads(line)
                if row.get("text"):
                    texts.append(row["text"])
    return texts


def main():
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = BertForMaskedLM.from_pretrained(MODEL_NAME)

    texts = load_texts(CPSDD)
    print(f"CPSDD 文本数: {len(texts)}")

    ds = Dataset.from_dict({"text": texts})
    ds = ds.map(lambda x: tokenizer(x["text"], truncation=True,
                                    padding="max_length", max_length=128), batched=True)
    ds.set_format("torch", columns=["input_ids", "attention_mask", "token_type_ids"])

    data_collator = DataCollatorForLanguageModeling(tokenizer=tokenizer, mlm=True, mlm_probability=0.15)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)

    os.makedirs(OUT_DIR, exist_ok=True)
    args = TrainingArguments(
        output_dir=os.path.join(OUT_DIR, "checkpoints"),
        num_train_epochs=1,
        per_device_train_batch_size=16,
        learning_rate=3e-5,
        logging_steps=200,
        report_to=[],
        save_strategy="no",
    )
    trainer = Trainer(model=model, args=args, train_dataset=ds,
                      data_collator=data_collator)
    trainer.train()

    model.save_pretrained(OUT_DIR)
    tokenizer.save_pretrained(OUT_DIR)
    print(f"领域模型已保存到 {OUT_DIR}")


if __name__ == "__main__":
    main()

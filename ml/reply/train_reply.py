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
V2 = os.getenv("REPLY_CANDIDATE") == "v2"
AUGMENT = V2 and os.getenv("REPLY_AUGMENT") == "1"
CANDIDATE = "reply_bert_v2_augmented" if AUGMENT else "reply_bert_v2_candidate"
if V2:
    DATA_DIR = os.path.join(BASE, "data", "upgrade")
    OUT_DIR = os.path.join(BASE, "data", "models", CANDIDATE)
    MODEL_NAME = os.getenv("REPLY_BASE", MODEL_NAME)


def load_jsonl(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def make_dataset(rows, tokenizer):
    from augmentation import training_weights
    weights = training_weights(rows)
    ds = Dataset.from_list([dict(row, sample_weight=w) for row,w in zip(rows,weights)])
    def encode(batch):
        args = (batch["context"], batch["text"]) if V2 else (batch["text"],)
        return tokenizer(*args, truncation=True, padding="max_length", max_length=MAX_LEN)
    ds = ds.map(encode, batched=True)
    ds = ds.map(lambda x: {
        "aggression_labels": x["aggression"],
        "sunshine_labels": x["sunshine"],
    })
    ds.set_format("torch", columns=["input_ids", "attention_mask", "token_type_ids", "sample_weight",
                                    "aggression_labels", "sunshine_labels"])
    return ds


def main():
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    config = BertConfig.from_pretrained(MODEL_NAME)
    model = ReplyBert.from_pretrained(MODEL_NAME, config=config)

    filename = "reply_augmented.jsonl" if AUGMENT else "reply_train.jsonl"
    train_rows = load_jsonl(os.path.join(DATA_DIR, filename))
    val_rows = load_jsonl(os.path.join(DATA_DIR, "reply_val.jsonl"))
    if V2:
        test_rows = load_jsonl(os.path.join(DATA_DIR, "reply_test.jsonl"))
        import sys
        sys.path.insert(0, BASE)
        from prepare_upgrade import check_reply
        check_reply([train_rows, val_rows, test_rows])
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
        label_names=["aggression_labels", "sunshine_labels"],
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

    if V2:
        from sklearn.metrics import classification_report, mean_absolute_error
        pred = trainer.predict(make_dataset(test_rows, tokenizer)).predictions
        ag, support = pred
        labels = ["攻击" if a >= .65 else "友善" if s >= .7 else "中性" for a,s in zip(ag,support)]
        metrics = classification_report([r["label"] for r in test_rows], labels, output_dict=True, zero_division=0)
        metrics["training_split"] = filename
        for field, values in (("aggression",ag),("sunshine",support)):
            metrics[field+"_mae"] = float(mean_absolute_error([r[field] for r in test_rows], values))
        with open(os.path.join(OUT_DIR, "test_metrics.json"), "w", encoding="utf8") as fp:
            json.dump(metrics, fp, ensure_ascii=False, indent=2)
    trainer.save_model(OUT_DIR)
    tokenizer.save_pretrained(OUT_DIR)
    print(f"回复友善度模型已保存到 {OUT_DIR}")


if __name__ == "__main__":
    main()

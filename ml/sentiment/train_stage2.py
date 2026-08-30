"""Stage2-only 重训：加载 stage1_best -> risk + hard negatives + normal replay(1:1) -> 修过度报警。

参数：
  loss: sentiment=0.4 emergency=1.0 valence=0.15
  lr=4e-6, epoch=2
  risk : replay = 1 : 1 (去掉 risk×2)
  加入 risk_hard_negatives

输出: data/models/multitask_bert_v2_final/
"""
import os
import json
import random
import torch
import shutil
from transformers import (BertConfig, AutoTokenizer, Trainer, TrainingArguments)
from datasets import Dataset
from model import MultiTaskBert

BASE = os.path.join(os.path.dirname(__file__), "..")
DATA_DIR = os.path.join(BASE, "data", "sentiment")
STAGE1 = os.path.join(BASE, "data", "models", "multitask_bert_v2", "stage1_best")
OUT_DIR = os.path.join(BASE, "data", "models", "multitask_bert_v2_final")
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
    s = r.get("sentiment")
    if s is None and "label" in r:
        s = r["label"]
    if s is None:
        s = 2
    emg = r.get("emergency")
    e = _EMG_MAP.get(emg, 0) if isinstance(emg, str) else (int(emg) if emg is not None else 0)
    v = r.get("valence")
    if v is None:
        v = 5.0 if s == 1 else (-5.0 if s == 0 else 0.0)
    return {"text": text, "sentiment": int(s), "emergency": e, "valence": float(v)}


def load_norm(path):
    return [normalize_row(r) for r in load_jsonl(path) if r.get("text")]


def make_dataset(rows, tokenizer):
    ds = Dataset.from_list(rows)
    ds = ds.map(lambda x: tokenizer(x["text"], truncation=True,
                                    padding="max_length", max_length=MAX_LEN), batched=True)
    ds = ds.map(lambda x: {
        "labels": x["sentiment"], "emergency_labels": x["emergency"], "valence_labels": x["valence"]})
    ds.set_format("torch", columns=["input_ids", "attention_mask", "labels", "emergency_labels", "valence_labels"])
    return ds


class MultiTaskTrainer(Trainer):
    def __init__(self, w_sent=1.0, w_emg=1.0, w_val=0.5, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.w_sent, self.w_emg, self.w_val = w_sent, w_emg, w_val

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
    tokenizer = AutoTokenizer.from_pretrained(STAGE1)
    config = BertConfig.from_pretrained(STAGE1)
    model = MultiTaskBert.from_pretrained(STAGE1, config=config)  # 加载 stage1_best
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)

    # ---- 数据 ----
    syn = load_norm(os.path.join(DATA_DIR, "synthetic", "train.jsonl"))
    risk = load_norm(os.path.join(DATA_DIR, "risk", "risk_train.jsonl"))
    hard_neg = load_norm(os.path.join(DATA_DIR, "risk", "risk_hard_negatives.jsonl"))
    hard_train = load_norm(os.path.join(DATA_DIR, "risk", "risk_hard_train.jsonl"))  # 边界样本(2400)
    evalc = load_norm(os.path.join(DATA_DIR, "eval", "campus_val.jsonl"))
    synval = load_norm(os.path.join(DATA_DIR, "synthetic", "val.jsonl"))
    hard = load_norm(os.path.join(DATA_DIR, "synthetic", "hard_test.jsonl"))
    print(f"risk={len(risk)} hard_neg={len(hard_neg)} hard_train={len(hard_train)} syn={len(syn)}")

    # risk 侧 = risk_train + hard_neg + risk_hard_train ；normal replay 约 1:1
    random.seed(7)
    risk_side = risk + hard_neg + hard_train
    replay_n = len(risk_side)
    replay = random.sample(syn, min(replay_n, len(syn)))
    stage2_rows = risk_side + replay
    print(f"Stage2: risk侧={len(risk_side)} replay={len(replay)} total={len(stage2_rows)}")
    train2 = make_dataset(stage2_rows, tokenizer)
    val_rows = evalc + synval + hard
    val = make_dataset(val_rows, tokenizer)

    os.makedirs(OUT_DIR, exist_ok=True)
    ckpt_dir = os.path.join(OUT_DIR, "checkpoints")
    if os.path.exists(ckpt_dir):
        shutil.rmtree(ckpt_dir)

    print("===== Stage2 重训 (修过度报警) =====")
    args2 = TrainingArguments(
        output_dir=ckpt_dir, num_train_epochs=2,
        per_device_train_batch_size=16, per_device_eval_batch_size=16,
        learning_rate=4e-6, eval_strategy="epoch", save_strategy="epoch",
        load_best_model_at_end=True, metric_for_best_model="eval_loss",
        logging_steps=100, report_to=[],
    )
    trainer2 = MultiTaskTrainer(model=model, args=args2, train_dataset=train2, eval_dataset=val,
                                w_sent=0.4, w_emg=1.0, w_val=0.15)
    trainer2.train()
    model.save_pretrained(OUT_DIR)
    tokenizer.save_pretrained(OUT_DIR)
    print("Stage2 重训完成，模型已保存到", OUT_DIR)


if __name__ == "__main__":
    main()

"""Stage3：保守微调拉回 sentiment，保护 emergency。
加载当前风险最优(Stage2/ multitask_bert_v2_final)，
数据：sentiment hard_train(3900) + campus_train(523) + synthetic replay
lr=2e-6, epoch=1,
loss: sentiment=1.0, emergency=0.2, valence=0.2（降 emergency 权重保护）
评估：campus_val SentF1 / hard_test SentF1 / risk_hard EmgF1
输出: data/models/multitask_bert_v2_final (覆盖)
"""
import os, random, json, shutil, torch
from transformers import (BertConfig, AutoTokenizer, Trainer, TrainingArguments)
from datasets import Dataset
from model import MultiTaskBert

BASE = os.path.join(os.path.dirname(__file__), "..")
DATA_DIR = os.path.join(BASE, "data", "sentiment")
START = os.path.join(BASE, "data", "models", "multitask_bert_v2_final")  # Stage2 起点
OUT_DIR = os.path.join(BASE, "data", "models", "multitask_bert_v2_final")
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
    ds = ds.map(lambda x: {"labels": x["sentiment"], "emergency_labels": x["emergency"],
                           "valence_labels": x["valence"]})
    ds.set_format("torch", columns=["input_ids", "attention_mask", "labels", "emergency_labels", "valence_labels"])
    return ds


class MultiTaskTrainer(Trainer):
    def __init__(self, w_sent=1.0, w_emg=0.2, w_val=0.2, *args, **kwargs):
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
    tokenizer = AutoTokenizer.from_pretrained(START)
    config = BertConfig.from_pretrained(START)
    model = MultiTaskBert.from_pretrained(START, config=config)  # 从 Stage2 加载
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)

    # 数据：hard_train + campus + synthetic replay（不加大 risk）
    hard_train = load_norm(os.path.join(DATA_DIR, "synthetic", "hard_train.jsonl"))
    campus = load_norm(os.path.join(DATA_DIR, "real", "campus_train.jsonl"))
    syn = load_norm(os.path.join(DATA_DIR, "synthetic", "train.jsonl"))
    # 评估集
    evalc = load_norm(os.path.join(DATA_DIR, "eval", "campus_val.jsonl"))
    sint_hard = load_norm(os.path.join(DATA_DIR, "synthetic", "hard_test.jsonl"))
    print(f"hard_train={len(hard_train)} campus={len(campus)}")

    random.seed(11)
    replay = random.sample(syn, 3000)
    stage3_rows = hard_train + campus + replay
    train3 = make_dataset(stage3_rows, tokenizer)
    val_rows = evalc + sint_hard
    val = make_dataset(val_rows, tokenizer)
    print(f"Stage3 train={len(stage3_rows)}")

    os.makedirs(OUT_DIR, exist_ok=True)
    ckpt = os.path.join(OUT_DIR, "checkpoints_s3")
    if os.path.exists(ckpt):
        shutil.rmtree(ckpt)
    args3 = TrainingArguments(
        output_dir=ckpt, num_train_epochs=1,
        per_device_train_batch_size=16, per_device_eval_batch_size=16,
        learning_rate=2e-6, eval_strategy="epoch", save_strategy="epoch",
        load_best_model_at_end=True, metric_for_best_model="eval_loss",
        logging_steps=100, report_to=[],
    )
    trainer3 = MultiTaskTrainer(model=model, args=args3, train_dataset=train3, eval_dataset=val,
                                w_sent=1.0, w_emg=0.2, w_val=0.2)
    trainer3.train()
    model.save_pretrained(OUT_DIR)
    tokenizer.save_pretrained(OUT_DIR)
    print("Stage3 完成，模型已保存到", OUT_DIR)


if __name__ == "__main__":
    main()

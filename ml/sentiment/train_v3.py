"""V3 targeted fine-tuning：定向修复"学业失败/否定结果 → 负向情绪"。

checkpoint: multitask_bert_v2_final
数据: sentiment_hard_academic_failure(A学业失败负向 + B否定反例) + campus/main replay + 少量 hard sentiment replay
低学习率, sentiment 主导, emergency 低权重保护
输出: multitask_bert_v3_academic_hard（不覆盖 v2_final）
"""
import os, json, random, torch
from transformers import (BertConfig, AutoTokenizer, Trainer, TrainingArguments)
from datasets import Dataset
from model import MultiTaskBert

BASE = os.path.join(os.path.dirname(__file__), "..")
DATA = os.path.join(BASE, "data", "sentiment")
CKPT = os.path.join(BASE, "data", "models", "multitask_bert_v2_final")
OUT_DIR = os.path.join(BASE, "data", "models", "multitask_bert_v3_academic_hard")
MAX_LEN = 128
_EMG_MAP = {"正常": 0, "关注": 1, "紧急": 2, "normal": 0, "attention": 1, "urgent": 2}


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()] if os.path.exists(p) else []


def norm(r):
    text = r.get("text", "")
    s = r.get("sentiment")
    if s is None and "label" in r:
        s = r["label"]
    s = int(s) if s is not None else 2
    emg = r.get("emergency")
    e = _EMG_MAP.get(emg, 0) if isinstance(emg, str) else (int(emg) if emg is not None else 0)
    v = r.get("valence")
    if v is None:
        v = 5.0 if s == 1 else (-5.0 if s == 0 else 0.0)
    return {"text": text, "sentiment": s, "emergency": e, "valence": float(v)}


def make_ds(rows, tok):
    ds = Dataset.from_list(rows)
    ds = ds.map(lambda x: tok(x["text"], truncation=True, padding="max_length", max_length=MAX_LEN), batched=True)
    ds = ds.map(lambda x: {"labels": x["sentiment"], "emergency_labels": x["emergency"], "valence_labels": x["valence"]})
    ds.set_format("torch", columns=["input_ids", "attention_mask", "labels", "emergency_labels", "valence_labels"])
    return ds


class MultiTaskTrainer(Trainer):
    def __init__(self, w_sent=1.0, w_emg=1.0, w_val=0.5, *a, **k):
        super().__init__(*a, **k)
        self.w_sent, self.w_emg, self.w_val = w_sent, w_emg, w_val

    def compute_loss(self, model, inputs, num_items_in_batch=None, return_outputs=False):
        labels = inputs.pop("labels", None)
        el = inputs.pop("emergency_labels", None)
        vl = inputs.pop("valence_labels", None)
        o = model(**inputs, labels=labels, emergency_labels=el, valence_labels=vl,
                  w_sent=self.w_sent, w_emg=self.w_emg, w_val=self.w_val)
        loss = o["loss"]
        return (loss, o) if return_outputs else loss


def main():
    tok = AutoTokenizer.from_pretrained(CKPT)
    model = MultiTaskBert.from_pretrained(CKPT, config=BertConfig.from_pretrained(CKPT))
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(dev)

    # A. 学业失败 hard 语料（重点）
    hard = [norm(r) for r in load_jsonl(os.path.join(DATA, "synthetic", "sentiment_hard_academic_failure.jsonl"))]
    # B. 否定反例（含在 hard 里）
    # replay：campus + 少量 synthetic + 少量 risk
    campus = [norm(r) for r in load_jsonl(os.path.join(DATA, "real", "campus_train.jsonl"))]
    random.seed(7)
    syn = random.sample([norm(r) for r in load_jsonl(os.path.join(DATA, "synthetic", "train.jsonl"))], 1200)
    # risk 少量保护 emergency
    risk = random.sample([norm(r) for r in load_jsonl(os.path.join(DATA, "risk", "risk_train.jsonl"))], 300)

    train_rows = hard + campus + syn + risk
    print(f"V3 train: hard={len(hard)} campus={len(campus)} syn_replay={len(syn)} risk={len(risk)} total={len(train_rows)}")
    train = make_ds(train_rows, tok)
    val = make_ds([norm(r) for r in load_jsonl(os.path.join(DATA, "synthetic", "hard_test.jsonl"))][:500], tok)

    os.makedirs(OUT_DIR, exist_ok=True)
    args = TrainingArguments(
        output_dir=os.path.join(OUT_DIR, "checkpoints"), num_train_epochs=2,
        per_device_train_batch_size=16, per_device_eval_batch_size=16,
        learning_rate=8e-6, eval_strategy="epoch", save_strategy="epoch",
        load_best_model_at_end=True, metric_for_best_model="eval_loss",
        logging_steps=50, report_to=[], )
    trainer = MultiTaskTrainer(model=model, args=args, train_dataset=train, eval_dataset=val,
                               w_sent=1.0, w_emg=0.2, w_val=0.2)  # sentiment 主导, emergency 保护
    trainer.train()
    model.save_pretrained(OUT_DIR)
    tok.save_pretrained(OUT_DIR)
    print("V3 已保存到", OUT_DIR)


if __name__ == "__main__":
    main()

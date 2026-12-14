"""V3 targeted fine-tuning：多领域情感 blind spot 修复。

checkpoint: multitask_bert_v2_final
数据: sentiment_hard_v3_multidomain(3000) + campus + old hard replay + main replay + risk/risk_hard replay
emergency_loss_mask: 3000 条 sentiment hard 的 emergency 不参与 loss(只修 sentiment/valence)，emergency 由 risk replay 保护。
输出: multitask_bert_v3_multidomain（不覆盖 v2_final）
"""
import os, json, random, torch
from transformers import (BertConfig, AutoTokenizer, Trainer, TrainingArguments)
from datasets import Dataset
from model import MultiTaskBert

BASE = os.path.join(os.path.dirname(__file__), "..")
DATA = os.path.join(BASE, "data", "sentiment")
CKPT = os.path.join(BASE, "data", "models", "multitask_bert_v2_final")
OUT_DIR = os.path.join(BASE, "data", "models", "multitask_bert_v3_multidomain")
MAX_LEN = 128
_EMG_MAP = {"正常": 0, "关注": 1, "紧急": 2, "normal": 0, "attention": 1, "urgent": 2}


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()] if os.path.exists(p) else []


_SENT_MAP = {"negative": 0, "positive": 1, "neutral": 2, "负向": 0, "正向": 1, "中性": 2}


def norm(r, emg_train=True):
    text = r.get("text", "")
    s = r.get("sentiment")
    if s is None and "label" in r:
        s = r["label"]
    if isinstance(s, str):
        s = _SENT_MAP.get(s, 2)
    s = int(s) if s is not None else 2
    emg = r.get("emergency")
    e = _EMG_MAP.get(emg, 0) if isinstance(emg, str) else (int(emg) if emg is not None else 0)
    v = r.get("valence")
    if v is None:
        v = 5.0 if s == 1 else (-5.0 if s == 0 else 0.0)
    # emergency_loss_mask: 0=不训emergency, 1=训
    mask = 1 if emg_train else 0
    if "emergency_loss_mask" in r:
        mask = int(r["emergency_loss_mask"])
    return {"valence_loss_mask": int(r.get("valence") is not None), "text": text, "sentiment": s, "emergency": e, "valence": float(v), "emergency_loss_mask": mask}


def make_ds(rows, tok):
    ds = Dataset.from_list(rows)
    ds = ds.map(lambda x: tok(x["text"], truncation=True, padding="max_length", max_length=MAX_LEN), batched=True)
    ds = ds.map(lambda x: {"labels": x["sentiment"], "emergency_labels": x["emergency"],
                           "valence_labels": x["valence"], "valence_loss_mask": x["valence_loss_mask"], "emergency_loss_mask": x["emergency_loss_mask"]})
    ds.set_format("torch", columns=["input_ids", "attention_mask", "labels",
                                    "emergency_labels", "valence_labels", "valence_loss_mask", "emergency_loss_mask"])
    return ds


class MultiTaskTrainer(Trainer):
    def __init__(self, w_sent=1.0, w_emg=1.0, w_val=0.5, *a, **k):
        super().__init__(*a, **k)
        self.w_sent, self.w_emg, self.w_val = w_sent, w_emg, w_val

    def compute_loss(self, model, inputs, num_items_in_batch=None, return_outputs=False):
        labels = inputs.pop("labels", None)
        el = inputs.pop("emergency_labels", None)
        vl = inputs.pop("valence_labels", None)
        emg_mask = inputs.pop("emergency_loss_mask", None)
        val_mask = inputs.pop("valence_loss_mask", None)
        o = model(**inputs, labels=labels, emergency_labels=el, valence_labels=vl,
                  emergency_loss_mask=emg_mask, valence_loss_mask=val_mask,
                  w_sent=self.w_sent, w_emg=self.w_emg, w_val=self.w_val)
        loss = o["loss"]
        return (loss, o) if return_outputs else loss


def main(upgrade=False):
    output = os.path.join(BASE, "data", "models", "multitask_bert_v4_candidate") if upgrade else OUT_DIR
    tok = AutoTokenizer.from_pretrained(CKPT)
    model = MultiTaskBert.from_pretrained(CKPT, config=BertConfig.from_pretrained(CKPT))
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(dev)

    if upgrade:
        folder = os.path.join(BASE, "data", "upgrade")
        def partition(name):
            rows = load_jsonl(os.path.join(folder, "sentiment_" + name + ".jsonl"))
            if not rows:
                raise ValueError("Run ml/prepare_upgrade.py first")
            return make_ds([norm(r) for r in rows], tok)
        train, val = partition("train"), partition("val")
    else:
        # V3 multidomain hard（3000, emergency_loss_mask=0）
        hard = [norm(r) for r in load_jsonl(os.path.join(DATA, "sentiment_hard_v3_multidomain.jsonl"))]
        random.seed(7)
        # replay
        campus = [norm(r) for r in load_jsonl(os.path.join(DATA, "real", "campus_train.jsonl"))]
        old_hard = random.sample([norm(r) for r in load_jsonl(os.path.join(DATA, "synthetic", "hard_train.jsonl"))], 1200)
        main_rep = random.sample([norm(r) for r in load_jsonl(os.path.join(DATA, "synthetic", "train.jsonl"))], 1800)
        # risk replay 保护 emergency（mask=1）
        risk = [norm(r) for r in load_jsonl(os.path.join(DATA, "risk", "risk_train.jsonl"))]
        risk = random.sample(risk, min(1000, len(risk)))

        train_rows = hard + campus + old_hard + main_rep + risk
        print(f"V3 train: hard={len(hard)} campus={len(campus)} old_hard={len(old_hard)} main={len(main_rep)} risk={len(risk)} total={len(train_rows)}")
        emg_mask0 = sum(1 for r in train_rows if r["emergency_loss_mask"] == 0)
        print(f"emergency_mask=0(只修sentiment)={emg_mask0}, mask=1(训emergency)={len(train_rows)-emg_mask0}")
        train = make_ds(train_rows, tok)
        val = make_ds([norm(r) for r in load_jsonl(os.path.join(DATA, "synthetic", "hard_test.jsonl"))][:500], tok)

    os.makedirs(output, exist_ok=True)
    args = TrainingArguments(
        output_dir=os.path.join(output, "checkpoints"), num_train_epochs=2,
        per_device_train_batch_size=16, per_device_eval_batch_size=16,
        learning_rate=8e-6, eval_strategy="epoch", save_strategy="epoch",
        load_best_model_at_end=True, metric_for_best_model="eval_loss",
        label_names=["labels","emergency_labels","valence_labels"],
        logging_steps=50, report_to=[], )
    trainer = MultiTaskTrainer(model=model, args=args, train_dataset=train, eval_dataset=val,
                               w_sent=1.0, w_emg=0.2, w_val=0.2)
    trainer.train()
    trainer.save_model(output)
    tok.save_pretrained(output)
    print("模型已保存到", output)


if __name__ == "__main__":
    import sys
    main(upgrade="--v4" in sys.argv)

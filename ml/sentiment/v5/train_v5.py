# -*- coding: utf-8 -*-
"""V5 训练：V5-A / V5-B / V5-C。

V5-A: 新校园 13400（train 12060/val 1340） + 情感强度回归任务
V5-B: 新校园 + 4000 条旧语料（同 strata 分层抽样）
V5-C: 同 B 数据（混合语料） + sentiment class weights + emergency class weights
       + valence SmoothL1/Huber + 同方差不确定性(unlearned) 多任务加权

初始化：multitask_bert_v3_multidomain（当前 5051 正式模型）
输出：ml/data/models/v5_experiments/V5-A / V5-B / V5-C
"""
import os, sys, json, math, argparse
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from datasets import Dataset
from safetensors.torch import load_file
from transformers import AutoTokenizer, BertConfig, Trainer, TrainingArguments

HERE = os.path.dirname(os.path.abspath(__file__))
SENT = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, SENT)
from model import MultiTaskBert

BASE_DIR = os.path.normpath(os.path.join(SENT, ".."))
CKPT = os.path.join(BASE_DIR, "data", "models", "multitask_bert_v3_multidomain")
OUT_ROOT = os.path.join(BASE_DIR, "data", "models", "v5_experiments")
DATA = os.path.join(HERE, "data")
MAX_LEN = 128


class MultiTaskBertV5(MultiTaskBert):
    """V5-C 用：额外可学习三个任务的 log-variance（同方差不确定性加权）。"""
    def __init__(self, config):
        super().__init__(config)
        # initial: exp(-s) = [1.0, 1.0, 0.5] == base task weights
        self.log_vars = nn.Parameter(torch.tensor([0.0, 0.0, math.log(2.0)]))


def load_rows(name):
    return [json.loads(l) for l in open(os.path.join(DATA, name), encoding="utf-8") if l.strip()]


def load_v3_model(model_cls=MultiTaskBert, with_logvars=False):
    """从 V3 权重初始化；修复 transformers 5.16 不识别旧 LayerNorm gamma/beta 键的问题。
    205/205 keys 全部载入（with_logvars=True 时 log_vars 保留初始化）。"""
    cfg = BertConfig.from_pretrained(CKPT)
    m = model_cls(cfg)
    sd = load_file(os.path.join(CKPT, "model.safetensors"))
    sd = {k[:-5] + "weight" if k.endswith(".gamma") else (k[:-4] + "bias" if k.endswith(".beta") else k): v
          for k, v in sd.items()}
    missing, unexpected = m.load_state_dict(sd, strict=False)
    assert not unexpected, unexpected[:5]
    assert set(missing) <= ({"log_vars"} if with_logvars else set()), missing[:5]
    print("loaded V3 weights: matched", len(sd) - len(unexpected), "/", len(sd), "missing", missing[:3])
    return m


def make_ds(rows, tok):
    ds = Dataset.from_list(rows)
    ds = ds.map(lambda x: tok(x["text"], truncation=True, padding="max_length", max_length=MAX_LEN), batched=True)
    ds = ds.map(lambda x: {"labels": x["sentiment"], "emergency_labels": x["emergency"],
                           "valence_labels": x["valence"],
                           "emergency_loss_mask": x["emergency_loss_mask"],
                           "valence_loss_mask": x["valence_loss_mask"]})
    ds.set_format("torch", columns=["input_ids", "attention_mask", "labels",
                                    "emergency_labels", "valence_labels",
                                    "emergency_loss_mask", "valence_loss_mask"])
    return ds


def macro_f1(y_true, y_pred, n):
    f1s = []
    for c in range(n):
        tp = sum(1 for a, b in zip(y_true, y_pred) if a == c and b == c)
        fp = sum(1 for a, b in zip(y_true, y_pred) if a != c and b == c)
        fn = sum(1 for a, b in zip(y_true, y_pred) if a == c and b != c)
        f1 = (2 * tp / (2 * tp + fp + fn)) if (2 * tp + fp + fn) else 0.0
        f1s.append(f1)
    return sum(f1s) / n, f1s


class V5Trainer(Trainer):
    def __init__(self, variant, sent_w=None, emg_w=None, *a, **k):
        super().__init__(*a, **k)
        self.variant = variant
        self.register_buffer_or_attr = None
        self.sent_w = sent_w
        self.emg_w = emg_w

    def compute_loss(self, model, inputs, num_items_in_batch=None, return_outputs=False):
        labels = inputs.pop("labels")
        el = inputs.pop("emergency_labels")
        vl = inputs.pop("valence_labels")
        emg_mask = inputs.pop("emergency_loss_mask")
        val_mask = inputs.pop("valence_loss_mask")
        o = model(input_ids=inputs["input_ids"], attention_mask=inputs["attention_mask"])
        sl = o["sentiment_logits"]; eml = o["emergency_logits"]; val = o["valence"]

        if self.variant == "C":
            loss_s = F.cross_entropy(sl, labels, weight=self.sent_w.to(sl.device))
            le_all = F.cross_entropy(eml, el, weight=self.emg_w.to(sl.device), reduction="none")
            loss_v_all = F.smooth_l1_loss(val, vl.float(), reduction="none", beta=2.0)
        else:
            loss_s = F.cross_entropy(sl, labels)
            le_all = F.cross_entropy(eml, el, weight=torch.tensor([1.0, 2.5, 4.0], device=sl.device), reduction="none")
            loss_v_all = (val - vl.float()).square()

        m = emg_mask.float()
        loss_e = (le_all * m).sum() / m.sum().clamp_min(1.0)
        vm = val_mask.float()
        loss_v = (loss_v_all * vm).sum() / vm.sum().clamp_min(1.0)

        if self.variant == "C":
            s = model.log_vars
            loss = torch.exp(-s[0]) * loss_s + s[0] + torch.exp(-s[1]) * loss_e + s[1] + torch.exp(-s[2]) * loss_v + s[2]
        else:
            loss = 1.0 * loss_s + 1.0 * loss_e + 0.5 * loss_v

        outs = {"loss": loss, "sentiment_logits": sl, "emergency_logits": eml, "valence": val}
        return (loss, outs) if return_outputs else loss


def compute_metrics(eval_pred):
    preds = eval_pred.predictions
    labels = eval_pred.label_ids
    if isinstance(preds, dict):
        s = preds["sentiment_logits"]; e = preds["emergency_logits"]; v = preds["valence"]
    else:
        # transformers may turn the dict into a tuple (with possibly 'loss' first)
        t = tuple(preds)
        s, e, v = t[0], t[1], t[2]
    s = np.asarray(s); e = np.asarray(e); v = np.asarray(v).reshape(-1)
    if isinstance(labels, (tuple, list)) and len(labels) >= 3:
        yl = np.asarray(labels[0]); ye = np.asarray(labels[1]); yv = np.asarray(labels[2]).reshape(-1)
    else:
        yl = np.asarray(labels)
        ye = None; yv = None
    sp = s.argmax(-1); ep = e.argmax(-1)
    acc = float((sp == yl).mean())
    mf1, f1s = macro_f1(list(yl), list(sp), 3)
    emf1, ef1s = macro_f1(list(ye), list(ep), 3)
    res = {"sentiment_acc": acc, "sentiment_macro_f1": mf1, "emergency_macro_f1": emf1}
    if yv is not None:
        res["valence_mae"] = float(np.abs(v - yv).mean())
        res["valence_rmse"] = float(np.sqrt(((v - yv) ** 2).mean()))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", required=True, choices=["A", "B", "C"])
    ap.add_argument("--epochs", type=int, default=5)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--smoke", type=int, default=0)
    ap.add_argument("--out", default="")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    torch.manual_seed(args.seed); np.random.seed(args.seed)
    v = args.variant
    tr = load_rows(f"v5{v.lower()}_train.jsonl")
    va = load_rows(f"v5{v.lower()}_val.jsonl")
    if args.smoke:
        tr = tr[:args.smoke]; va = va[:max(50, args.smoke // 5)]
    print(f"V5-{v}: train={len(tr)} val={len(va)}")

    tok = AutoTokenizer.from_pretrained(CKPT)
    if v == "C":
        model = load_v3_model(MultiTaskBertV5, with_logvars=True)
    else:
        model = load_v3_model(MultiTaskBert)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(dev)

    train_ds = make_ds(tr, tok); val_ds = make_ds(va, tok)

    out = args.out or os.path.join(OUT_ROOT, f"V5-{v}")
    os.makedirs(out, exist_ok=True)

    # class weights for C (balanced inverse-frequency from training distribution)
    if v == "C":
        sc = torch.bincount(torch.tensor([r["sentiment"] for r in tr]), minlength=3).float()
        ec = torch.bincount(torch.tensor([r["emergency"] for r in tr]), minlength=3).float()
        sent_w = (len(tr) / (3 * sc))
        emg_w = (len(tr) / (3 * ec))
        print("V5-C class weights: sent", sent_w.tolist(), "emg", emg_w.tolist())
    else:
        sent_w = None; emg_w = None

    targs = TrainingArguments(
        output_dir=os.path.join(out, "checkpoints"),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch,
        per_device_eval_batch_size=32,
        learning_rate=args.lr,
        weight_decay=0.01,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="sentiment_macro_f1",
        greater_is_better=True,
        save_total_limit=3,
        logging_steps=50,
        report_to=[],
        seed=args.seed,
        data_seed=args.seed,
        bf16=torch.cuda.is_available() and torch.cuda.is_bf16_supported(),
        label_names=["labels", "emergency_labels", "valence_labels"],
    )
    trainer = V5Trainer(variant=v, sent_w=sent_w, emg_w=emg_w, model=model, args=targs,
                        train_dataset=train_ds, eval_dataset=val_ds, compute_metrics=compute_metrics)
    trainer.train()
    trainer.save_model(out)
    tok.save_pretrained(out)
    print("saved to", out)
    m = trainer.evaluate()
    print("final eval:", json.dumps(m, ensure_ascii=False))
    json.dump({k: float(v) for k, v in m.items() if isinstance(v, (int, float))},
              open(os.path.join(out, "final_eval.json"), "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()

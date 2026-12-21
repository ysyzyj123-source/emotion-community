"""Train a complementary three-head Chinese MacBERT expert on the existing V5 split."""
import json
import math
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
from safetensors.torch import save_file, load_file
from torch import nn
from torch.nn import functional as F
from transformers import BertConfig, BertModel, BertTokenizer, get_linear_schedule_with_warmup

from checkpoint import ROOT, SOURCE, SHA256, digest

HERE = Path(__file__).resolve().parent
V5 = HERE.parent / "v5"
sys.path.insert(0, str(HERE.parent / "v6"))
from evaluate import metrics
from fusion import TASKS
from infer import VAL, read_rows

SEED = 2026
EPOCHS = 4
BATCH = 32
MAX_LENGTH = 160
BEST = ROOT / "expert.safetensors"
DEVICE = "cuda"


class Expert(nn.Module):
    def __init__(self, source=SOURCE):
        super().__init__()
        config = BertConfig.from_pretrained(str(source))
        self.bert = BertModel(config, add_pooling_layer=False)
        self.head = nn.Sequential(nn.LayerNorm(2 * config.hidden_size), nn.Dropout(0.15),
                                  nn.Linear(2 * config.hidden_size, 7))

    def forward(self, ids, mask):
        states = self.bert(input_ids=ids, attention_mask=mask).last_hidden_state
        mean = (states * mask.unsqueeze(-1)).sum(1) / mask.sum(1, keepdim=True)
        scores = self.head(torch.cat([states[:, 0], mean], dim=1)).float()
        return scores[:, :3], scores[:, 3:6], scores[:, 6].clamp(-10, 10)


def load_expert(trained):
    model = Expert()
    if trained:
        model.load_state_dict(load_file(str(BEST)))
    else:
        path = SOURCE / "pytorch_model.bin"
        if digest(path) != SHA256:
            raise ValueError("Unexpected MacBERT file")
        raw = torch.load(path, map_location="cpu", weights_only=True)
        state = {k.removeprefix("bert.").replace(".gamma", ".weight").replace(".beta", ".bias"): v
                 for k, v in raw.items() if k.startswith(("bert.embeddings.", "bert.encoder."))}
        state.pop("embeddings.position_ids", None)
        model.bert.load_state_dict(state, strict=True)
    return model.to(DEVICE)


def encode(texts):
    tokenizer = BertTokenizer(vocab=str(SOURCE / "vocab.txt"))
    batch = tokenizer(texts, truncation=True, max_length=MAX_LENGTH, padding=True, return_tensors="pt")
    ids, mask = batch.input_ids, batch.attention_mask
    if len(tokenizer) != 21128 or ids.max() < 1000:
        raise ValueError("Invalid tokenizer")
    return ids.to(DEVICE), mask.to(DEVICE), mask.sum(1).numpy()


def batches(encoded, shuffle=False):
    ids, mask, lengths = encoded
    order = np.argsort(lengths + (np.random.rand(len(lengths)) * 12 if shuffle else 0))
    blocks = list(np.array_split(order, math.ceil(len(order) / BATCH)))
    if shuffle:
        random.shuffle(blocks)
    for indices in blocks:
        width = math.ceil(lengths[indices].max() / 8) * 8
        idx = torch.as_tensor(indices, device=DEVICE)
        yield idx, ids[:, :width].index_select(0, idx), mask[:, :width].index_select(0, idx)


@torch.inference_mode()
def infer(model, encoded):
    model.eval()
    output = torch.empty(len(encoded[2]), 7, device=DEVICE)
    for idx, ids, mask in batches(encoded):
        s, e, v = model(ids, mask)
        output[idx] = torch.cat([s, e, v[:, None]], dim=1)
    array = output.cpu().numpy()
    return array[:, :3], array[:, 3:6], array[:, 6]


def utility(m):
    return (m["sentiment_macro_f1"] + m["emergency_macro_f1"]
            + 0.25 * m["urgent_recall"] - 0.1 * m["valence_mae"])


def train():
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    rows = read_rows(V5 / "data/v5c_train.jsonl")
    val = read_rows(VAL)
    if len(rows) != 16060 or len(val) != 1340 or {r["text"] for r in rows} & {r["text"] for r in val}:
        raise ValueError("Check V5 split")
    encoded = encode([r["text"] for r in rows])
    valid = encode([r["text"] for r in val])
    truth = tuple(np.array([r[key] for r in val]) for key in TASKS)
    keys = (*TASKS, "emergency_loss_mask", "valence_loss_mask")
    targets = torch.tensor([[r[key] for key in keys] for r in rows], device=DEVICE)
    model = load_expert(False)
    optimizer = torch.optim.AdamW([{"params": model.bert.parameters(), "lr": 1.5e-5},
                                   {"params": model.head.parameters(), "lr": 1e-4}],
                                  weight_decay=0.01, fused=True)
    steps = EPOCHS * math.ceil(len(rows) / BATCH)
    schedule = get_linear_schedule_with_warmup(optimizer, int(0.08 * steps), steps)
    weights = torch.tensor([1., 2., 3.], device=DEVICE)
    best = -np.inf
    history = []
    start = time.monotonic()
    print("Training", torch.cuda.get_device_name(), steps, flush=True)
    for epoch in range(1, EPOCHS + 1):
        model.train()
        for step, (idx, ids, mask) in enumerate(batches(encoded, True), 1):
            optimizer.zero_grad(set_to_none=True)
            y, risk, intensity, rm, vm = targets[idx].T
            with torch.autocast("cuda", dtype=torch.bfloat16):
                s, e, v = model(ids, mask)
            sent_loss = F.cross_entropy(s, y.long(), label_smoothing=0.03)
            risk_loss = F.cross_entropy(e, risk.long(), reduction="none", weight=weights)
            reg_loss = F.smooth_l1_loss(v, intensity, reduction="none", beta=1.)
            loss = (sent_loss + (risk_loss * rm).sum() / rm.sum().clamp_min(1)
                    + 0.35 * (reg_loss * vm).sum() / vm.sum().clamp_min(1))
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1., error_if_nonfinite=True)
            optimizer.step()
            schedule.step()
            if step % 100 == 0 or step == 1:
                print(epoch, step, round(loss.item(), 4), round(time.monotonic() - start, 1), flush=True)
        scores = metrics(truth, infer(model, valid))
        history.append(scores)
        print("validation", epoch, scores, flush=True)
        if utility(scores) > best:
            best = utility(scores)
            temp = BEST.with_suffix(".tmp")
            save_file(model.state_dict(), str(temp))
            temp.replace(BEST)
        (ROOT / "epochs.json").write_text(json.dumps(history, indent=2), encoding="utf8")


if __name__ == "__main__":
    train()

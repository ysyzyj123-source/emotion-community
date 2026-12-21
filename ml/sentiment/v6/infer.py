"""Run fresh, frozen V3 and V5-C inference on the 1,340-row V5 validation set."""

import hashlib
import json
from pathlib import Path
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
V5 = HERE.parent / "v5"
DATA = V5 / "data"
VAL = DATA / "new_val.jsonl"
LOCAL = HERE / "local"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_rows(path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def main():
    sys.path.insert(0, str(V5))
    import torch
    from eval_v5 import load_model, predict
    from train_v5 import CKPT, OUT_ROOT

    rows = read_rows(VAL)
    texts = [row["text"] for row in rows]
    if len(texts) != 1340 or len(set(texts)) != len(texts):
        raise ValueError("Expected 1,340 unique validation texts")
    train_texts = {row["text"] for row in read_rows(DATA / "v5c_train.jsonl")}
    overlap = len(set(texts) & train_texts)
    if overlap:
        raise ValueError(f"{overlap} validation texts occur in V5-C training data")

    checkpoints = {"V3": Path(CKPT), "V5-C": Path(OUT_ROOT) / "V5-C"}
    weights = {name: path / "model.safetensors" for name, path in checkpoints.items()}
    hashes = {name: digest(path) for name, path in weights.items()}
    manifest = {
        "validation_sha256": digest(VAL),
        "validation_rows": len(rows),
        "exact_text_overlap_v5c_train": overlap,
        "weights_sha256": hashes,
        "device": torch.cuda.get_device_name() if torch.cuda.is_available() else "CPU",
        "torch": str(torch.__version__),
        "max_tokens": 128,
        "batch_size": 32,
    }
    arrays = {key: np.array([row[key] for row in rows])
              for key in ("sentiment", "emergency", "valence")}
    arrays["text_length"] = np.array([len(text) for text in texts])
    print(f"Fresh inference: {len(rows)} rows per model on {manifest['device']}", flush=True)
    for name, path in checkpoints.items():
        tokenizer, model = load_model(str(path), is_v3=name == "V3")
        model.requires_grad_(False).eval()
        with torch.inference_mode():
            outputs = predict(tokenizer, model, texts, batch=manifest["batch_size"])
        for task, output in zip(("sentiment", "emergency", "valence"), outputs, strict=True):
            shape = (len(rows),) if task == "valence" else (len(rows), 3)
            if output.shape != shape or not np.isfinite(output).all():
                raise ValueError(f"Invalid {name} {task} outputs: {output.shape}")
            arrays[f"{name}_{task}"] = output
        del model
        print(f"{name}: {len(rows)} predictions complete", flush=True)

    if hashes != {name: digest(path) for name, path in weights.items()}:
        raise RuntimeError("A frozen weight file changed during inference")
    LOCAL.mkdir(exist_ok=True)
    temporary = LOCAL / "predictions.tmp.npz"
    np.savez_compressed(temporary, **arrays, manifest=json.dumps(manifest))
    temporary.replace(LOCAL / "predictions.npz")


if __name__ == "__main__":
    main()

"""Frozen V7 inference and artifact verification."""
import json
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

from ensemble import RECIPE, ROOT, SOURCE, BEST, OUT_ROOT, digest, fingerprints, fuse

FROZEN = ROOT.parent / "frozen_v7_20261221"
MANIFEST = Path(__file__).with_name("frozen.json")


def hashes(folder):
    return {p.relative_to(folder).as_posix(): digest(p)
            for p in sorted(folder.rglob("*")) if p.is_file()}


def verify():
    if hashes(FROZEN) != json.loads(MANIFEST.read_text(encoding="utf8")):
        raise ValueError("V7 snapshot fingerprint mismatch")


def freeze():
    recipe = json.loads(RECIPE.read_text(encoding="utf8"))
    if fingerprints(recipe["models"]) != recipe["sha256"]:
        raise ValueError("V7 source fingerprint mismatch")
    with tempfile.TemporaryDirectory(dir=ROOT.parent) as temp:
        stage = Path(temp) / "snapshot"
        stage.mkdir()
        shutil.copyfile(RECIPE, stage / "recipe.json")
        for name in recipe["models"]:
            target = stage / name
            target.mkdir()
            source = SOURCE if name == "MacBERT" else Path(OUT_ROOT) / name
            for path in source.iterdir():
                if path.suffix == ".json" or path.name in ("vocab.txt", "model.safetensors"):
                    shutil.copyfile(path, target / path.name)
            if name == "MacBERT":
                shutil.copyfile(BEST, target / "model.safetensors")
        manifest = hashes(stage)
        stage.rename(FROZEN)
        MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf8")


class Runtime:
    def __init__(self, device):
        import torch
        from transformers import BertTokenizer
        from safetensors.torch import load_file
        from train import Expert
        from ensemble import load_model

        verify()
        self.device = device
        self.torch = torch
        self.recipe = json.loads((FROZEN / "recipe.json").read_text(encoding="utf8"))
        self.experts = {}
        for name in self.recipe["models"]:
            path = FROZEN / name
            if name == "MacBERT":
                tokenizer = BertTokenizer(vocab=str(path / "vocab.txt"))
                model = Expert(path)
                model.load_state_dict(load_file(str(path / "model.safetensors")))
            else:
                tokenizer, model = load_model(str(path))
            self.experts[name] = tokenizer, model.eval().requires_grad_(False).to(device)

    def predict(self, texts):
        from scipy.special import softmax

        raw = {}
        with self.torch.inference_mode():
            for name, (tokenizer, model) in self.experts.items():
                macbert = name == "MacBERT"
                batch = tokenizer(texts, truncation=True, padding=True,
                                  max_length=160 if macbert else 128, return_tensors="pt").to(self.device)
                if macbert:
                    s, e, v = model(batch.input_ids, batch.attention_mask)
                else:
                    out = model(**batch)
                    s, e, v = (out[key] for key in ("sentiment_logits", "emergency_logits", "valence"))
                raw[name] = softmax(s.cpu().numpy(), axis=1), softmax(e.cpu().numpy(), axis=1), v.cpu().numpy()
        return fuse(raw, self.recipe["weights"])


if __name__ == "__main__":
    if sys.argv[1:] == ["freeze"]:
        freeze()
    verify()
    print("Verified", len(hashes(FROZEN)), "V7 files")

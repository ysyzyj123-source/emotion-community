"""Fetch a pinned public MacBERT checkpoint. Only model files are requested."""
from pathlib import Path
import hashlib

import requests

ROOT = Path(__file__).resolve().parents[2] / "data/models/v7"
SOURCE = ROOT / "macbert-large"
REVISION = "1cf2677c782975600ce58e2961656b1b29eddbae"
SHA256 = "4737fa54397e1090c49e2de6e6329e21f044c9e2476275adb9522de6b1c22e9a"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download():
    SOURCE.mkdir(parents=True, exist_ok=True)
    for name in ("config.json", "vocab.txt", "pytorch_model.bin"):
        path = SOURCE / name
        if path.exists() and (name != "pytorch_model.bin" or digest(path) == SHA256):
            continue
        url = f"https://huggingface.co/hfl/chinese-macbert-large/resolve/{REVISION}/{name}"
        temp = path.with_suffix(".part")
        with requests.get(url, stream=True, timeout=60) as response:
            response.raise_for_status()
            with temp.open("wb") as stream:
                for chunk in response.iter_content(1024 * 1024):
                    stream.write(chunk)
        if name == "pytorch_model.bin" and digest(temp) != SHA256:
            raise ValueError("MacBERT checksum mismatch")
        temp.replace(path)
        print(name, path.stat().st_size, flush=True)


if __name__ == "__main__":
    download()

"""Read a UTF-8 JSON array of texts from stdin and return offline V7 decisions."""
import json
import sys

from ensemble import predict_texts


if __name__ == "__main__":
    texts = json.load(sys.stdin)
    if not isinstance(texts, list) or not all(isinstance(t, str) and t.strip() for t in texts):
        raise SystemExit("Expected an array of nonempty strings")
    print(json.dumps(predict_texts(texts), ensure_ascii=False, allow_nan=False))

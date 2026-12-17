"""Check actual inference endpoints without creating posts or changing model artifacts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from time import perf_counter
from urllib.request import ProxyHandler, Request, build_opener


FROZEN_VERSIONS = {
    "sentiment": "v3_multidomain",
    "topic": "topic_fusion_v3_human_lr",
    "reply": "v1",
    "search": "hybrid_search_v1",
}


def verify(name, port, path, payload, timeout, frozen=False):
    start = perf_counter()
    req = Request(f"http://127.0.0.1:{port}{path}", json.dumps(payload).encode(),
                  {"Content-Type": "application/json"})
    try:
        with build_opener(ProxyHandler({})).open(req, timeout=timeout) as response:
            body = json.load(response)
        version = body.get("model_version")
        if name == "sentiment":
            valid = body.get("sentiment") in ("正向", "中性", "负向") and body.get(
                "emergency") in ("正常", "关注", "紧急")
        elif name == "topic":
            valid = bool(body.get("final_category") or body.get("category"))
        elif name == "reply":
            valid = (body.get("label") in ("友善", "中性", "攻击")
                     and all(isinstance(body.get(key), (int, float))
                             and 0 <= body[key] <= 1 for key in ("aggression", "sunshine")))
        else:
            data = body.get("data") or {}
            valid = body.get("code") == 0 and isinstance(data.get("items"), list)
            if frozen:
                with build_opener(ProxyHandler({})).open(
                    f"http://127.0.0.1:{port}/health", timeout=timeout
                ) as response:
                    version = json.load(response).get("data", {}).get("version")
        if frozen and version != FROZEN_VERSIONS[name]:
            raise ValueError(f"expected {FROZEN_VERSIONS[name]}, got {version}")
        if not valid:
            raise ValueError("unexpected response fields")
        return {"service": name, "ok": True, "model_version": version,
                "milliseconds": round((perf_counter() - start) * 1000)}
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        return {"service": name, "ok": False, "error": str(exc)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=float, default=8)
    parser.add_argument("--frozen", action="store_true")
    args = parser.parse_args()
    cases = [
        ("sentiment", 5051, "/predict", {"text": "今天顺利完成了小组作业，感觉很开心。"}),
        ("topic", 5052, "/predict", {"text": "复习高等数学时怎样整理期末考试的错题？"}),
        ("reply", 5053, "/predict", {"text": "可以先做一道题，我们一起看看。",
                                    "context": "我在复习高等数学。"}),
        ("search", 5054, "/search", {"q": "期末复习", "top_k": 3}),
    ]
    with ThreadPoolExecutor(max_workers=len(cases)) as pool:
        results = list(pool.map(lambda case: verify(*case, args.timeout, args.frozen), cases))
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return int(not all(item["ok"] for item in results))


if __name__ == "__main__":
    raise SystemExit(main())

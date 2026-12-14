"""Run isolated candidate experiments, never replace live weights or migrate MySQL."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def run(*args, **flags):
    env = dict(os.environ, PYTHONUTF8="1", REPLY_CANDIDATE="", SENTIMENT_CANDIDATE="",
               SEARCH_RANKER="hybrid")
    env.update(flags)
    subprocess.run([sys.executable, "-B", *args], cwd=ROOT, env=env, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["check","reply","sentiment","search","all"])
    stage = parser.parse_args().stage
    import prepare_upgrade
    import unittest
    import test_upgrade
    prepare_upgrade.reply()
    prepare_upgrade.sentiment()
    suite = unittest.defaultTestLoader.loadTestsFromModule(test_upgrade)
    if not unittest.TextTestRunner().run(suite).wasSuccessful():
        raise SystemExit(1)
    from reply.baseline import compare
    import json
    report = []
    for name in ("train", "augmented"):
        train = prepare_upgrade.load("upgrade/reply_"+name)
        for result in compare(train, prepare_upgrade.load("upgrade/reply_val"),
                              prepare_upgrade.load("upgrade/reply_test")):
            report.append(dict(split=name, **result))
            print("TF-IDF 5NN", name, result)
    (prepare_upgrade.OUT/"reply_baseline.json").write_text(
        json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    if stage in ("reply", "all"):
        run("reply/train_reply.py", REPLY_CANDIDATE="v2")
    if stage in ("sentiment", "all"):
        run("sentiment/evaluate_gold_bert_v3.py")
        run("sentiment/train_v3.py", "--v4")
        run("sentiment/evaluate_gold_bert_v3.py", SENTIMENT_CANDIDATE="v4")
    if stage in ("search", "all"):
        run("search/eval_search_mixed.py")

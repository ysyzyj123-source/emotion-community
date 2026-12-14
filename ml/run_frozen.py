"""Reproduce local CUDA experiments. No Torch imports, service changes or DB writes."""
import gc
import hashlib
import json
from pathlib import Path

import prepare_upgrade
import probe_reply
import probe_risk
import probe_candidate
import probe_search
import probe_review
from frozen_gpu import DATA, ROOT


def fingerprint(p):
    with p.open("rb") as fp:
        return hashlib.file_digest(fp,"sha256").hexdigest()


if __name__=="__main__":
    prepare_upgrade.reply()
    prepare_upgrade.sentiment()
    for experiment in (probe_reply, probe_risk, probe_candidate, probe_search, probe_review):
        experiment.main()
        gc.collect()
    artifacts = sorted((DATA/"upgrade").glob("*.jsonl"))
    artifacts += [DATA/"sentiment/review_challenge.tsv", ROOT.parent/"backend/app/services/review.py",
                  ROOT/"probe_review.py", ROOT/"sentiment/risk_policy.py", ROOT/"frozen.cu", ROOT/"frozen_gpu.py",
                  next((DATA/"models/hf_cache/models--shibing624--text2vec-base-chinese/snapshots").glob("*/model.safetensors")),
                  DATA/"models/multitask_bert_v3_multidomain/model.safetensors"]
    record = {"sha256":{p.relative_to(ROOT.parent).as_posix():fingerprint(p) for p in artifacts}}
    for filename in ("candidate_report","frozen_report","risk_gpu","review_gpu"):
        record[filename]=json.loads((DATA/"upgrade"/(filename+".json")).read_text(encoding="utf8"))
    record["search"]=(DATA/"upgrade/search_gpu.txt").read_text(encoding="utf8").splitlines()
    (DATA/"upgrade/gpu_audit.json").write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf8")

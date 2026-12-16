"""Process dated anonymized JSONL batches into isolated LDA candidates."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[1]/"data"/"models"
BASE = ROOT/"topic_lda_v2"
STOP = set("的 了 是 在 和 我 你 他 她 它 也 都 就 很 要 会 能 不 有 好 想 这 那 怎么 什么 一个 今天 晚上 感觉 觉得 吗 啊 呀 吧".split())


def batch(files, seen):
    for path in files:
        for line in path.read_text(encoding="utf8").splitlines():
            if not line.strip():
                continue
            text = json.loads(line)["text"].strip()
            fingerprint = hashlib.sha256("".join(text.split()).encode()).hexdigest()
            if text and fingerprint not in seen:
                seen.add(fingerprint)
                yield text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inbox",type=Path)
    parser.add_argument("--base",type=Path,default=BASE)
    parser.add_argument("--holdout", type=Path, help="独立评估 JSONL，测试文本不参与增量训练")
    args = parser.parse_args()
    if not args.inbox.is_dir():
        parser.error("批次目录不存在")
    previous = args.base/"monitor.json"
    seen = set(json.loads(previous.read_text(encoding="utf8"))["seen"]) if previous.exists() else set()
    validation_keys = set()
    validation = list(batch([args.holdout], validation_keys)) if args.holdout else []
    if seen & validation_keys:
        parser.error("评估数据与既有增量批次重叠")
    train_keys = seen | validation_keys
    texts = list(batch(sorted(args.inbox.glob("*.jsonl")),train_keys))
    seen = train_keys - validation_keys
    if not texts:
        print("没有新样本")
        return
    import jieba
    from gensim import corpora
    from gensim.models import LdaModel
    model = LdaModel.load(str(args.base/"lda.model"))
    dictionary = corpora.Dictionary.load(str(args.base/"dictionary"))
    bows = []
    total = unknown = 0
    def tokenize(text):
        return [w for w in jieba.lcut(text) if len(w)>1 and w.strip() and w not in STOP]

    for text in texts:
        words = tokenize(text)
        bow,missing = dictionary.doc2bow(words,return_missing=True)
        total += len(words)
        unknown += sum(missing.values())
        if bow:
            bows.append(bow)
    if len(bows)<20:
        raise ValueError("有效文档不足 20，继续积累批次")
    def topics():
        return [set(w for w,_ in model.show_topic(t,10)) for t in range(model.num_topics)]
    held_out = [bow for text in validation if (bow := dictionary.doc2bow(tokenize(text)))]
    if args.holdout and not held_out:
        parser.error("评估集没有已知词汇")
    old = topics()
    before = float(model.log_perplexity(held_out)) if held_out else None
    model.update(bows)
    overlap = [len(a&b)/max(1,len(a)) for a,b in zip(old,topics())]
    report = dict(documents=len(texts),usable=len(bows),oov=unknown/max(total,1),
                  top10_retention=overlap,review_required=True,
                  training_log_perplexity=float(model.log_perplexity(bows)),
                  holdout_documents=len(held_out), holdout_before=before,
                  holdout_after=float(model.log_perplexity(held_out)) if held_out else None)
    print(json.dumps(report))
    name = hashlib.sha256(("".join(sorted(seen))+"|"+ "".join(sorted(validation_keys))+"|"+str(args.base.resolve())).encode()).hexdigest()[:16]
    target = ROOT/("candidate_"+name)
    if target.exists():
        print("已有相同候选",target)
        return
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        stage = Path(temp)/"model"
        stage.mkdir()
        model.save(str(stage/"lda.model"))
        dictionary.save(str(stage/"dictionary"))
        shutil.copyfile(args.base/"topic_map.json",stage/"topic_map.json")
        (stage/"monitor.json").write_text(json.dumps(dict(report,seen=sorted(seen))),encoding="utf8")
        LdaModel.load(str(stage/"lda.model"))
        stage.rename(target)
    print("待人工核对主题映射",target)


if __name__=="__main__":
    main()

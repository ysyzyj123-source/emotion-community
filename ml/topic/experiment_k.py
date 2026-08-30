"""K 值实验（两阶段：粗筛 -> 精筛，低负载，避免卡死）。
第一阶段粗筛: K=8/10/11/12/14/16, passes=8, coherence_sample=1500
第二阶段精筛: 粗筛前三名, passes=15, coherence_sample=3000
普通 LdaModel（非 multicore），串行，每K训练-算coh-保存-GC。
输出: data/models/topic_lda_experiments/{k*/} + k_experiment_results*.csv + k{*}_topics*.txt
"""
import os, json, time, gc, random
import jieba
from gensim import corpora
from gensim.models import LdaModel
from gensim.models.coherencemodel import CoherenceModel

BASE = os.path.join(os.path.dirname(__file__), "..")
CORPUS = os.path.join(BASE, "data", "topic", "search_corpus.jsonl")
OUT_ROOT = os.path.join(BASE, "data", "models", "topic_lda_experiments")
os.makedirs(OUT_ROOT, exist_ok=True)

STOPWORDS = set(
    "的 了 是 在 和 我 你 他 她 它 也 都 就 很 要 会 能 不 有 好 想 这 那 怎么 什么 一个 今天 晚上 感觉 觉得 吗 啊 呀 吧 一下 一起 知道 有个 遇到 有人 这事 状态 不到 好差 太低 怎么".split()
)

ITERATIONS = 80
CHUNKSIZE = 500
WORKERS = 1  # 不并行，避免多核顶满 CPU/内存


def tokenize(text):
    return [w for w in jieba.lcut(text) if w.strip() and w not in STOPWORDS and len(w) > 1]


def load_data():
    rows = [json.loads(l) for l in open(CORPUS, encoding='utf-8') if l.strip()]
    seen = set(); uniq = []
    for r in rows:
        if r["text"] not in seen:
            seen.add(r["text"]); uniq.append(r)
    tokenized = [tokenize(r["text"]) for r in uniq]
    tokenized = [t for t in tokenized if len(t) > 1]
    dictionary = corpora.Dictionary(tokenized)
    dictionary.filter_extremes(no_below=2, no_above=0.4)
    corpus = [dictionary.doc2bow(t) for t in tokenized]
    return tokenized, dictionary, corpus


def run_k(k, tokenized, dictionary, corpus, passes, sample_n, tag):
    kdir = os.path.join(OUT_ROOT, f"k{k}")
    os.makedirs(kdir, exist_ok=True)
    t0 = time.time()
    print(f"\n[{tag}] 训练 K={k} passes={passes}")
    lda = LdaModel(corpus, num_topics=k, id2word=dictionary,
                   passes=passes, iterations=ITERATIONS, chunksize=CHUNKSIZE,
                   random_state=42)
    ppl = float(lda.log_perplexity(corpus))

    # coherence：固定随机种子抽 sample_n 条，保证各 K 可比
    random.seed(42)
    sample_texts = random.sample(tokenized, min(sample_n, len(tokenized)))
    cm = CoherenceModel(model=lda, texts=sample_texts, dictionary=dictionary, coherence='c_v')
    cv = float(cm.get_coherence())
    train_time = round(time.time() - t0, 2)

    lda.save(os.path.join(kdir, "lda.model"))
    dictionary.save(os.path.join(kdir, "dictionary"))

    topic_lines = [f"K={k} ({tag})  Coherence={cv:.4f}  Perplexity={ppl:.4f}  train_time={train_time}s\n"]
    for tid, topic in lda.print_topics(num_topics=k, num_words=15):
        topic_lines.append(f"Topic {tid}:\n{topic}\n")
    suffix = "screen" if tag == "screen" else "refine"
    with open(os.path.join(OUT_ROOT, f"k{k}_topics_{suffix}.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(topic_lines))

    print(f"[{tag}] K={k}: Coherence={cv:.4f} Perplexity={ppl:.4f} time={train_time}s")
    del lda, cm
    gc.collect()
    return {"k": k, "coherence": round(cv, 4), "perplexity": round(ppl, 4),
            "train_time": train_time, "tag": tag}


def main():
    tokenized, dictionary, corpus = load_data()
    print(f"语料去重后 {len(tokenized)} 条, 词典 {len(dictionary)}")

    KS_SCREEN = [8, 10, 11, 12, 14, 16]

    # ---- 第一轮粗筛 ----
    print("===== 第一轮粗筛 (passes=8, sample=1500) =====")
    screen = []
    for k in KS_SCREEN:
        try:
            screen.append(run_k(k, tokenized, dictionary, corpus, passes=8, sample_n=1500, tag="screen"))
        except Exception as e:
            print(f"K={k} 失败: {e}")
    with open(os.path.join(OUT_ROOT, "k_experiment_results_screen.csv"), "w", encoding="utf-8") as f:
        f.write("k,coherence,perplexity,train_time\n")
        for r in screen:
            f.write(f"{r['k']},{r['coherence']},{r['perplexity']},{r['train_time']}\n")

    # ---- 粗筛前三名 -> 精筛 ----
    top3 = [r["k"] for r in sorted(screen, key=lambda x: -x["coherence"])[:3]]
    print(f"\n===== 粗筛前三名(按coherence): {top3} -> 精筛 =====")
    refine = []
    for k in top3:
        try:
            refine.append(run_k(k, tokenized, dictionary, corpus, passes=15, sample_n=3000, tag="refine"))
        except Exception as e:
            print(f"精筛 K={k} 失败: {e}")
    with open(os.path.join(OUT_ROOT, "k_experiment_results.csv"), "w", encoding="utf-8") as f:
        f.write("k,coherence,perplexity,train_time\n")
        for r in refine:
            f.write(f"{r['k']},{r['coherence']},{r['perplexity']},{r['train_time']}\n")

    print("\n=== 粗筛结果 ===")
    for r in screen:
        print(f"K={r['k']}: Coherence={r['coherence']} PPL={r['perplexity']}")
    print("\n=== 精筛结果(前三) ===")
    for r in refine:
        print(f"K={r['k']}: Coherence={r['coherence']} PPL={r['perplexity']}")


if __name__ == "__main__":
    main()

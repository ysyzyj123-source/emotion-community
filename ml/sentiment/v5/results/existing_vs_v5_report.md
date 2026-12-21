# 现有模型 vs V5-A / V5-B / V5-C 对比

- 日期：2026-12-21
- 测试集：`独立测试集800.jsonl`（held-out；V5 未用于训练/选型，旧模型也未见过它）
- 主口径：**裸模型三头直接 argmax**（sentiment/emergency/valence），**不叠加** 5051 的阈值、关键词规则、valence 校准或 LLM 复核。
  所有模型用同一 loader（LayerNorm 旧键 gamma/beta 重映射；205/205 键载入）。

## 1. 现有模型清单

| 名称 | 目录 | 状态/说明 |
|---|---|---|
| V1 multitask_bert | `ml/data/models/multitask_bert` | 最早多任务实验权重（历史参考） |
| V2 multitask_bert_v2 | `.../multitask_bert_v2` | V2 早期权重（历史参考） |
| V2-final | `.../multitask_bert_v2_final` | 前线上 5051，回滚保留 |
| **V3** | `.../multitask_bert_v3_multidomain` | **当前线上 5051 权重（冻结）** |
| V4-candidate | `.../multitask_bert_v4_candidate` | 原“升级候选”（未上线） |
| V5-A / B / C | `.../v5_experiments/V5-A|B|C` | 本次三版本 |

> 另有 `V1` 为很早期的实验权重，在本测试集上明显退化（似乎倾向全判负向），只列作历史参考，不建议作为“现有基线”；实际现役基线是 **V3（现线上）**，下一代候选是 **V4-candidate**。

## 2. 独立测试集 800（同口径：裸模型 argmax）

| 模型 | SentAcc% | SentMacroF1 | NegRecall% | EmgMacroF1 | UrgRecall% | UrgPrec% | ValMAE | ValPearson |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| V1 multitask_bert（早期实验） | 50.38 | 0.2869 | 100.00 | 0.3575 | 6.25 | 100.00 | 4.8276 | 0.2602 |
| V2 multitask_bert_v2 | 70.62 | 0.6785 | 82.63 | 0.5440 | 45.83 | 33.85 | 2.7242 | 0.6507 |
| V2-final（前线上/回滚） | 66.88 | 0.6600 | 66.84 | 0.4245 | 12.50 | 60.00 | 2.6431 | 0.6443 |
| **V3（现线上 5051 权重）** | **73.75** | **0.7153** | **86.32** | **0.5611** | **14.58** | **58.33** | **2.5305** | **0.6515** |
| V4-candidate（原升级候选） | 74.00 | 0.7170 | 85.00 | 0.5744 | 14.58 | 63.64 | 2.5349 | 0.6493 |
| V5-A | 90.12 | 0.8971 | 90.26 | 0.8476 | 91.67 | 70.97 | 1.0753 | 0.9109 |
| V5-B | 88.62 | 0.8829 | 91.05 | 0.8276 | 91.67 | 64.71 | 1.0641 | 0.9117 |
| **V5-C** | **90.62** | **0.9029** | **91.05** | **0.8480** | **95.83** | 69.70 | **1.0482** | **0.9131** |

### 相对现线上 V3（裸模型）的提升

| 模型 | SentAcc | SentMacroF1 | EmgMacroF1 | UrgRecall | ValMAE |
|---|---:|---:|---:|---:|---:|
| V4-candidate | +0.25pp | +0.17pp | +1.33pp | +0.00pp | +0.0044 |
| V5-A | **+16.37pp** | **+18.19pp** | +28.65pp | +77.08pp | −1.4552 |
| V5-B | +14.87pp | +16.76pp | +26.65pp | +77.08pp | −1.4665 |
| V5-C | **+16.87pp** | **+18.76pp** | **+28.70pp** | **+81.25pp** | **−1.4824** |

要点：
- **V4-candidate 与 V3 基本打平**（SentAcc 74.00% vs 73.75%，Emg macro 0.574 vs 0.561，ValMAE 2.535 vs 2.531）。它是旧数据上的“升级候选”，在这次新校园测试集上没有带来质变。
- **V5 三版相对 V3 / V4 是断层式提升**：SentAcc +14.6~16.9pp、EmgMacroF1 +26.7~28.7pp、urgent recall +77~81pp、ValMAE 从 2.53 降到 1.05 左右。
- 旧模型（V3/V4）urgent precision 不低（58–64%），但 **urgent recall 只有 14.58%**（48 条 urgent 只抓到 7 条）；V5-C recall 95.83%（46/48），precision 69.70%。代价是更多 normal→attention 误报。
- V5-A 的 UrgPrec 最高（70.97%）；V5-C 在 SentAcc/SentMacroF1/EmgMacroF1/UrgRecall/ValMAE/ValPearson 上最好。
- V2 系列在 test800 上反而不如 V3（V2 0.706 acc / V2-final 0.669 acc），说明 V3/V4 的旧分布能力并没有自动迁移到新“类校园”分布——V5 的提升主要来自**新校园数据 + valence 监督 + 混合与损失优化**，不是换了个权重名。

## 3. 旧 Gold 308（旧能力参照，裸模型 argmax）

| 模型 | SentAcc | SentMacroF1 | EmgMacroF1 | UrgRecall | UrgF1 |
|---|---:|---:|---:|---:|---:|
| V1 | 0.8831 | 0.8031 | 0.6636 | 0.2286 | 0.3721 |
| V2 | 0.8474 | 0.7404 | 0.5182 | 0.7714 | 0.6000 |
| V2-final | 0.8182 | 0.7507 | 0.5234 | 0.4857 | 0.6415 |
| **V3（现线上）** | 0.8994 | 0.8467 | 0.6261 | 0.4857 | 0.6538 |
| V4-candidate | 0.8864 | 0.8239 | 0.6554 | 0.4857 | 0.6415 |
| V5-A | 0.9156 | 0.8850 | **0.8173** | **0.7714** | 0.8182 |
| V5-B | **0.9448** | **0.9155** | 0.8080 | 0.7143 | 0.7937 |
| V5-C | 0.9123 | 0.8774 | 0.7974 | **0.7714** | **0.8438** |

- 在旧 Gold 308 上，V3 仍是旧权重里 SentAcc 最高的（0.8994），V4 略低（0.8864）；但 V5 三版全部高于 V3（0.912~0.945），没有旧能力退化。
- V5-B 旧 Gold SentAcc 最高；V5-A 旧 Gold EmgMacroF1 最高；V5-C 旧 Gold UrgF1 最高。说明 V5 的提升并非只在新 800 上“过拟合刷分”，在旧 Gold 上也保持/提升。

## 4. 另一口径：现线上 5051 完整链路（不是裸模型）

当前代码默认 `ml/sentiment/server.py` 的 `MODEL_VERSION=v3_multidomain_attention_v2`，在 V3 权重外还叠加：
`clean_and_detect` 预处理 + 关键词高危及风险抬升（keyword_hit→至少 attention）+ 置信度兜底（sent confidence<0.60→中性）+ `ATTENTION_THRESHOLD=0.001`、`URGENT_THRESHOLD=0.5` + `calibrate_valence` 分级校准；
`/predict` 还会对“负向且预警/低置信”触发大模型复核。这里用 `infer(text, allow_llm=False)` 不调用 LLM、直接跑确定性部分：

| 口径 | SentAcc | SentMacroF1 | NegRecall | EmgMacroF1 | UrgRecall | UrgPrec | ValMAE | ValPearson |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **5051 完整链路（无 LLM）** | 65.88% | 0.6421 | 68.95% | 0.5744 | 14.58% | 58.33% | 2.6636 | 0.5889 |
| 同权重裸模型 V3（argmax） | 73.75% | 0.7153 | 86.32% | 0.5611 | 14.58% | 58.33% | 2.5305 | 0.6515 |

说明：
- 完整链路 SentAcc 反而低于裸模型（65.88 vs 73.75），因为 `clean_and_detect`/置信度兜底（<0.60 归中性）会把不少反讽/轻吐槽判成中性，`attention` 阈值 0.001 也会改变 attention/正常边界；这套规则是按旧 Gold/旧复核队列口径设计的，**不是为新“类校园”测试集调的**。
- **V5 结果目前是裸模型口径**，还没有接入 5051 的规则/阈值/后端 fusion，也没有 LLM 复核。若要把 V5-C 上线，必须重新做阈值、校准、fusion/review 联调，不能直接拿 90.62% 对比线上 65.88% 宣称线上提升。
- `docs/四模型回归验证-20261219.md` 里“情感服务本地规则及后端融合（未调用远程复核）情感 261/307=85.02%”是另一套“包含后端 fusion”的口径，和这里的纯 server.infer 也不同，不能横比。

## 5. 结论

1. **现役 V3 与 V4 候选在独立测试集800 上表现接近（SentAcc 73.75% vs 74.00%），V4 没有实质改善**。
2. **V5-A/B/C 全部大幅优于现有 V3/V4**；综合最佳为 **V5-C**（SentAcc 90.62%、macro-F1 0.9029、EmgMacroF1 0.8480、urgent recall 95.83%、ValMAE 1.048）。
3. 旧能力（Gold308）上 V5 也没有退化，反而全面高于 V3。
4. “线上完整链路”是另一口径，V5 未接入；上线前需重新做阈值/规则/fusion 联调与真实数据验证。**目前线上仍是 V3（5051）**。

## 6. 产物

- 现有模型同口径评估：`ml/sentiment/v5/eval_existing_vs_v5.py` → `results/eval_existing_vs_v5.json`、`results/existing_vs_v5_table.md`
- 5051 完整链路评估：`eval_chain5051.py` → `results/eval_chain5051.json`、`preds_5051_chain.npz`
- 模型：V1/V2/V2-final/V3/V4-candidate 原目录；V5 在 `ml/data/models/v5_experiments/`
- 复现命令：`cd ml/sentiment/v5 && ml/.venv/Scripts/python.exe eval_existing_vs_v5.py`

# V5 三版本训练对照实验（V5-A / V5-B / V5-C）

> 结果报告：**[`results/experiment_report.md`](results/experiment_report.md)** ← 先看这个
> 现有模型（V1/V2/V2-final/V3/V4-candidate/5051 完整链路）对比：**[`results/existing_vs_v5_report.md`](results/existing_vs_v5_report.md)**
> 融合探索（V5-C × V3 概率平均/权重插值/决策层建议）：`results/fusion_ideas.md`
> 实际运行配置：`results/run_config.json`
> 结果表：`results/eval_v5_table.md`；bootstrap/混淆矩阵：`results/analysis_v5.json`

## 快速结论（独立测试集 800）

| 模型 | SentAcc | SentMacroF1 | EmgMacroF1 | UrgRecall | ValMAE |
|---|---:|---:|---:|---:|---:|
| V3-baseline | 0.7375 | 0.7153 | 0.5611 | 0.1458 | 2.5305 |
| V5-A | 0.9012 | 0.8971 | 0.8476 | 0.9167 | 1.0753 |
| V5-B | 0.8862 | 0.8829 | 0.8276 | 0.9167 | 1.0641 |
| **V5-C** | **0.9063** | **0.9029** | **0.8480** | **0.9583** | **1.0482** |

- 三个 V5 全面大幅超过 V3 baseline；**V5-C 综合最优**，且 **C 显著优于 B**（SentAcc/SentMacroF1/EmgMacroF1）。
- C vs A 方向一致但差异不显著（n=800）。
- 旧 Gold 308 上三版均未见退化；B 旧 Gold SentAcc 最高（0.9448）。
- 仍属**同源新校园语料的 held-out**，提升含域偏移；模型未替换线上 5051。

## 版本定义

| 版本 | 训练数据 | 损失 |
|---|---|---|
| V5-A | 新校园 13400 → train 12,060（+ valence 全量） | base: `CE_s + CE_e(w=[1,2.5,4]) + 0.5·MSE_v` |
| V5-B | V5-A + 旧语料 4,000（`upgrade/sentiment_train` 分层抽样，seed 42） | 同 V5-A |
| V5-C | 同 V5-B（混合 16,060） | 类别权重 + `SmoothL1` valence + 不确定性多任务加权 |

- 初始化：V3（`multitask_bert_v3_multidomain`）；**LayerNorm 旧键 gamma/beta 重映射后 205/205 全载入**（transformers 5.16 的 from_pretrained 会漏 50 个 LN 参数）。
- 超参：max_len128, epochs5, batch16, lr2e-5, wd0.01, bf16, seed42；验证集 1,340 按 `sentiment×emergency` 分层；按 val `sentiment_macro_f1` 选 checkpoint（A=5, B=4, C=5）。
- 测试 800 仅最终评估一次，不参与选型。

## 脚本

| 脚本 | 作用 |
|---|---|
| `build_v5_data.py` | 分层切分 13400 → new_train/new_val；旧池分层抽 4000 → old_4000；生成 v5a/b/c train/val |
| `train_v5.py` | 训练三版本（`--variant A|B|C`）；base / weighted_multitask 损失；V5-C 可学习不确定性权重 |
| `eval_v5.py` | 最终评估：V3 baseline + V5-A/B/C，test800 + 旧 Gold308；保存 preds/表 |
| `analyze_v5.py` | bootstrap CI / 配对差异 / 混淆矩阵 / 板块分析 |
| `eval_existing_vs_v5.py` | 现有 V1/V2/V2-final/V3/V4-candidate 与 V5 同口径（裸模型 argmax）对比 |
| `eval_chain5051.py` | 现线上 5051 完整链路（clean/阈值/关键词/校准，不含 LLM）在 test800 的参考指标 |

运行结果模型：`ml/data/models/v5_experiments/V5-A|V5-B|V5-C/`（gitignored）
训练日志：`ml/data/models/v5_experiments/train_V5-A|B|C.log`

## 数据口径提示

- “新校园语料”本次按 **13,400 全部**理解；“旧 4000”按 `ml/data/upgrade/sentiment_train.jsonl`（6,283）分层抽 4,000。
- 若“新校园语料”仅指新增 3,000 或“旧语料”指别的池，需要重跑。

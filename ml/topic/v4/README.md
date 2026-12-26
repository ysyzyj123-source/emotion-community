# 帖子分类 V4 离线实验

在 Windows 上双击本目录的“试用分类.cmd”，输入中文帖子即可查看三个候选。模型不读写业务数据库，不接入外部复核，工作目录由脚本定位。依赖本机已恢复的 CUDA 环境、冻结编码器和新权重。请勿把其他来源的 joblib 文件放进模型目录。

## 训练与选型

| 名称 | 初始化与参数更新 | 人工样本每轮出现次数 | Focal γ | 种子 |
|---|---|---:|---:|---:|
| base_42 | 校园冻结 text2vec 的 BERT 全参数 | 4 | 0 | 42 |
| large_73 | V7 的 MacBERT-large 编码器，更新上 8 层 | 5 | 1 | 73 |
| base_2026 | 同 base_42 | 8 | 0.5 | 2026 |
| base_123 | 同 base_42，附加意图及多标签辅助损失 | 3 | 0.5 | 123 |

四组都重新初始化分类头。主任务为 12 类单选。每条人工标注语料按表内次数参与训练，校园语料一次。辅助意图由六组正则表达式生成弱标签，多标签只采用人工训练集已有的主次类别，未增加新的人工标注。不同组同时改变了多项条件，不能将差值归因于某一项。

沿用原始人工与校园划分。训练时仅读取留出文本作标准化精确去重。每组训练 4 轮，最大长度 160，批量 32，BF16，AdamW，8% 预热。按两套开发集 Macro-F1 的等权平均选轮次。另训练字符 1 至 3 元组 TF-IDF 逻辑回归并保留原冻结分类头作为对照。

验证集拟合每个模型的温度，再以四分之一为步长比较算术平均、几何平均、按前两名分差加权以及前三候选几何重排。这里的门控由分差计算，未另训门控网络或 Cross-Encoder。候选在两个开发集的 Macro-F1 都不能低于原分类头，然后按两者均值选优。多次比较会使验证成绩偏乐观，留出集只用于最终对照。分数不代表真实社区流量表现。

## 命令

在项目根目录使用 PowerShell。已有实验目录不会自动覆盖。重训前将 train.py 的 OUT 换成新目录。复现还需要本机忽略入库的数据文件和冻结权重。

~~~powershell
$env:HF_HUB_OFFLINE='1'
$py='ml\.venv\Scripts\python.exe'
& $py -X utf8 ml/topic/v4/test_v4.py
& $py -X utf8 ml/topic/v4/train.py A B C D
& $py -X utf8 ml/topic/v4/classical.py
& $py -X utf8 ml/topic/v4/ensemble.py --select
& $py -X utf8 ml/topic/v4/verify.py
& $py -X utf8 ml/topic/v4/evaluate.py
& $py -X utf8 ml/topic/v4/ensemble.py "周末想找人一起去图书馆复习"
~~~

输出目录为 ml/data/models/topic_v4_1226。selected.json 记录权重、温度、标签及校验值，validation.json 记录候选成绩，final.json 保存留出集成绩和混淆矩阵（行是真值、列是预测）。评估另列叠加强规则的结果，未调用大模型。使用本目录不会切换 5052 端口上的服务。

# Empathia · 大学生情感互助系统

> **Empathia**（源自 Empathy，共情）—— 名字寓意"情感感知 + 共情互助 + 温暖回应"，让每一次倾诉都被接住。

面向高校校园场景的匿名情感互助社区平台。让每一次倾诉都被接住：
**匿名发布 → 情感识别与紧急判定 → 话题分流与智能标签 → 社区展示与互助回应 → 风险预警与老师跟进**。

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | React + Vite（PC 端响应式） |
| 后端 | Python Flask（RESTful API） |
| 数据库 | MySQL（业务）+ Redis（缓存） |
| 智能模型 | 微调 BERT（情感/紧急程度）+ LDA（话题分流） |

## 目录结构

```
代码/
├── backend/            # Flask 后端服务
│   ├── app/
│   │   ├── api/        # RESTful 路由（蓝图）
│   │   ├── models/     # SQLAlchemy 数据模型
│   │   ├── services/   # 业务逻辑层
│   │   └── utils/      # 工具/通用方法
│   ├── run.py          # 启动入口
│   ├── config.py       # 配置
│   └── requirements.txt
├── frontend/           # React 前端
│   ├── src/
│   │   ├── api/        # 后端接口封装
│   │   ├── components/ # 复用组件
│   │   ├── pages/      # 页面
│   │   ├── router/     # 路由
│   │   └── store/      # 全局状态
│   ├── vite.config.js
│   └── package.json
├── ml/                 # 模型训练与推理
│   ├── sentiment/      # BERT 情感分析（微调）
│   ├── topic/          # LDA 话题分流
│   └── data/           # 语料与模型权重
├── database/           # MySQL 建表与初始化脚本
├── docs/               # 部署 / 说明文档
└── scripts/            # 辅助脚本
```

## 本地启动

需要 Python、Node.js 18+ 和 MySQL 8。Redis 用于板块列表缓存，连接失败时后端查询 MySQL。建议使用 Python 3.12 或 3.13，并确保虚拟环境里的模型依赖与解释器版本一致。

首次配置时，在 `backend/.env` 中填写 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_DB` 和固定的随机 `SECRET_KEY`。新库先导入 `database/schema.sql` 和 `database/init_data.sql`。已有库在后端目录执行 `backup_db.py` 和 `manage_db.py plan`，查看计划后执行 `manage_db.py upgrade`。

在项目根目录用 PowerShell 创建环境并安装依赖。

```powershell
python -m venv backend/.venv
python -m venv ml/.venv
& backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
& ml/.venv/Scripts/python.exe -m pip install -r ml/requirements.txt
npm --prefix frontend ci
& ./scripts/start_local.ps1 -CheckOnly
& ./scripts/start_local.ps1
```

浏览器打开 `http://127.0.0.1:5173`。日志位于 `.tmp`。启动脚本通过 Vite 代理检查 Flask 和 MySQL。模型预检检查依赖导入，启动后仍需检查四个模型端口的推理结果。可用 `-WithoutModels` 调试社区功能，或用 `-BackendPython` 和 `-ModelPython` 指定可用的解释器。

## 离线验收

### DeepSeek API 配置与检查

情感、风险和主题复核统一使用 DeepSeek V4.1 Flash（API 模型标识 `deepseek-flash`），明确关闭思考模式，以适配短文本分类和 JSON 输出。

发帖和回复支持最多 3 张静态图片（每张 4 MB）和 1 条语音（8 MB，浏览器录音最多 60 秒）。图片经后端解码、移除元数据并压缩为最长边不超过 1600 像素的 JPEG 后直接存储，不调用 DeepSeek 进行图片内容审核。语音暂不进行转写与内容审核。附件通过登录鉴权后读取，已下架帖子及隐藏回复的附件不可访问。

在本机 `backend/.env` 中新增 `DEEPSEEK_API_KEY=你的密钥`（不要提交、分享密钥），或者在启动前配置同名进程环境变量。桌面启动器和 `start_local.ps1` 将同一密钥传给后端及模型子进程。进程环境变量优先于文件配置；密钥变更后需重启已经运行的服务。未配置时保留本地模型推理。

从项目根目录执行 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/check_deepseek.ps1` 进行一次真实的最小 API 请求（可能产生少量费用）。返回码 0 表示收到生成结果，1 表示请求失败，2 表示未配置密钥。该脚本不会输出密钥或发送社区数据。

| 内容 | 运行方式 |
|---|---|
| Flask 业务回归 | 在 `backend` 运行 `python -m unittest discover -s tests` |
| 算法回归 | 在项目根目录运行 `python ml/test_upgrade.py` |
| 前端生产构建 | 在项目根目录运行 `npm --prefix frontend run build` |
| GPU 阈值实验 | 在数据分区和冻结编码器候选准备好后运行 `python ml/calibrate.py` |
| LDA 增量更新 | 运行 `python ml/topic/update_lda.py <匿名增量目录> --holdout <独立评估.jsonl>` |

LDA 批次文件采用 JSONL，每行包含一个 `text` 字段。可在 Windows 任务计划程序中用固定的模型解释器定期执行同一命令，候选输出位于 `ml/data/models/candidate_*`。检查 `monitor.json` 的词表外比例、主题代表词保留率和评估集分数。评估集得分改善仍需人工核对板块映射。后续批次可通过 `--base` 指定已验收的候选作为起点。

数据库备份、模型权重及离线实验输出保存在本机。其中数据库备份可能包含社区正文，应限制读取权限。

### 模型服务验收和定期更新

- 启动四个模型服务后，运行 `python scripts/check_model_services.py`。脚本通过本机实际推理请求验证返回字段，输出各服务耗时和可用的模型版本，任意服务异常时返回非零状态。
- Windows 任务计划程序可调用 `scripts/update_topic_batch.ps1 -Inbox <匿名训练批次目录> -Holdout <独立评估.jsonl>`。相同候选不会重复发布，并发执行由文件锁限制。可用 `-ModelPython` 选择解释器，用 `-Base` 选择已验收的候选作为更新起点。
- 若虚拟环境创建后项目目录或 Python 安装目录发生变更，用当前账号可运行的 Python 重建虚拟环境。复制旧环境时，启动器及二进制依赖仍可能指向旧安装。

### 使用项目内的 Python

旧虚拟环境的启动器无法访问原 Python 安装时，可运行 `scripts/prepare_model_python.ps1 -Archive <Python 3.13 Windows x64 可嵌入 ZIP>`。脚本在 `.tmp` 下创建解释器并复用现有 `ml/.venv/Lib/site-packages`，验证通过后把输出的路径传给启动脚本的 `-ModelPython` 参数。若模型已下载到本机，可设置 `TEXT2VEC_MODEL_PATH` 为 text2vec 快照目录，供主题和搜索服务直接加载。

### 本机模型验收

| 项目 | 基线 | 本轮候选 |
|---|---:|---:|
| 情感分类 Macro-F1（307 条） | 75.82% | 74.86% |
| 风险分级 Macro-F1（同一批 307 条） | 63.12% | 64.21% |
| 紧急类别召回（35 条） | 48.57% | 45.71% |
| 回复分类 Macro-F1（同一批 84 条） | 77.94% | 62.34% |

风险候选的紧急类别召回下降，回复候选的 Macro-F1 也下降，本轮服务继续使用既有权重。LDA 增量流程使用 32 条合成输入和 16 条独立构造的评估输入验收，分别有 26 条和 12 条包含词典词。训练词表外比例为 77.14%，该候选仅用于验证更新、保存和重载流程。

四个本机推理接口均通过实际调用。Flask 测试客户端使用隔离 SQLite 验证了带真实模型的发帖与回复落库，以及通过搜索服务返回结果。本次没有向 MySQL 社区数据写入测试帖子。

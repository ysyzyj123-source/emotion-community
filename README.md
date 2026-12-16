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

| 内容 | 运行方式 |
|---|---|
| Flask 业务回归 | 在 `backend` 运行 `python -m unittest discover -s tests` |
| 算法回归 | 在项目根目录运行 `python ml/test_upgrade.py` |
| 前端生产构建 | 在项目根目录运行 `npm --prefix frontend run build` |
| GPU 阈值实验 | 在数据分区和冻结编码器候选准备好后运行 `python ml/calibrate.py` |
| LDA 增量更新 | 运行 `python ml/topic/update_lda.py <匿名增量目录> --holdout <独立评估.jsonl>` |

LDA 批次文件采用 JSONL，每行包含一个 `text` 字段。可在 Windows 任务计划程序中用固定的模型解释器定期执行同一命令，候选输出位于 `ml/data/models/candidate_*`。检查 `monitor.json` 的词表外比例、主题代表词保留率和评估集分数。评估集得分改善仍需人工核对板块映射。后续批次可通过 `--base` 指定已验收的候选作为起点。

数据库备份、模型权重及离线实验输出保存在本机。其中数据库备份可能包含社区正文，应限制读取权限。

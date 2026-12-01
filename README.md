# 需求诊断顾问（Requirement Agent）

基于 LangChain + LangGraph 的智能需求分析 Agent：用户用自然语言描述项目想法，Agent 通过多轮对话澄清需求、检索知识库给出专业建议，最终自动生成一份结构化的《需求诊断报告》（支持 PDF 导出）。

## 界面预览

| 登录 | 需求分析入口 | 分析模式 |
|---|---|---|
| ![登录](docs/screenshots/01-login.png) | ![首页](docs/screenshots/02-home.png) | ![分析模式](docs/screenshots/03-analysis-mode.png) |

| 标准模板库 | 需求诊断报告 | 方案对比（含预算/工期） |
|---|---|---|
| ![模板库](docs/screenshots/04-templates.png) | ![诊断报告](docs/screenshots/05-report-overview.png) | ![方案对比](docs/screenshots/06-plan-compare.png) |

> 诊断报告示例：Agent 对"员工签到打卡小程序"需求自动产出项目概述、已具备/还缺失清单、MVP 与完整版双方案对比（预算 1~5 万 / 20~50 万，工期 3~6 周 / 8~14 周），可导出 MD / PDF / 长截图。

## 功能亮点

- **Agent 工具调用**：基于 LangChain Agent Loop，LLM 可主动调用知识库检索等工具完成诊断
- **RAG 知识库**：内置 8 篇需求分析领域知识文档（需求文档规范、技术选型、澄清问题清单、权限设计、预算报价等），Chroma 向量库 + 百炼 Embedding 检索
- **多轮记忆**：LangGraph Checkpoint 管理对话状态，支持跨轮次上下文延续
- **流式输出**：FastAPI + NDXML 流式响应，打字机效果实时呈现
- **报告导出**：对话结束后自动汇总为需求诊断报告，支持 PDF 导出
- **评测体系**：三层量化评测（检索 hit@k/MRR、决策 P/R/F1、生成要点覆盖率），离线/在线双模式跑分，版本对比报告——用数据回答"改了一版 prompt 后 Agent 是变好还是变坏"
- **前端**：Vue 3 + Vite，支持 PWA 移动端使用

## 评测体系（eval/）

为 Agent 建立了可复现的评测闭环，避免"凭感觉调 prompt"：

| 层 | 评测对象 | 指标 |
|---|---|---|
| 检索层 | `search_knowledge()` | hit@1、hit@3、MRR |
| 决策层 | `next_question()` 收尾判断 | 准确率、精确率、召回率、F1 |
| 生成层 | `generate_document()` 报告要点 | 要点覆盖率 |

- **golden set**：20 条标注用例（见 `eval/golden_set.json`），标注期望命中的知识库文档与收尾决策
- **双模式跑分**：`--mode offline` 读取预存快照离线计算指标（零依赖可复现）；`--mode live` 真调百炼 API 生成预测
- **版本对比**：`compare.py` 输出基线与迭代版的指标差异和逐条失败案例分析

```bash
cd eval
python run_eval.py --mode offline --version baseline --snapshot snapshots/baseline.json
python compare.py baseline v2   # 输出版本对比报告（Markdown）
```

迭代示例（baseline → v2：优化检索 top-k 与收尾规则后）：hit@1 `0.50 → 1.00`，MRR `0.60 → 1.00`，决策召回率 `0.33 → 1.00`（精确率保持 1.00，无过早收尾副作用）。

## 项目结构

```
├── backend/            # Python 后端
│   ├── agent_core.py   # Agent 核心循环（工具调用 + 多轮记忆）
│   ├── 04_build_kb.py  # 知识库构建脚本（文档向量化入库）
│   ├── 06_web_app.py   # FastAPI 应用入口（流式接口）
│   ├── pdf_export.py   # PDF 报告导出
│   ├── db.py           # 数据库访问
│   └── kb/             # 知识库原始文档（Markdown）
├── frontend/           # Vue 3 + Vite 前端
├── eval/               # 评测体系：golden set + 跑分脚本 + 版本对比
├── deploy/             # 部署脚本
├── Dockerfile / docker-compose.yml
└── .env.example        # 环境变量模板
```

## 技术栈

Python 3.10 · LangChain · LangGraph · ChromaDB · 阿里云百炼（OpenAI 兼容接口，qwen 系列）· FastAPI · Vue 3 · Docker

## 快速开始

```bash
# 1. 配置环境变量
cp .env.example .env
# 编辑 .env，填入你的百炼 API Key

# 2. 构建知识库（首次运行）
cd backend
pip install -r requirements.txt
python 04_build_kb.py

# 3. 启动后端
python 06_web_app.py

# 4. 启动前端
cd ../frontend
npm install
npm run dev
```

也可使用 Docker Compose 一键部署：

```bash
docker-compose up -d
```

## 说明

本项目为华北五省计算机竞赛参赛作品。知识库文档位于 `backend/kb/`，可根据自己的业务领域替换扩充。

> API Key 等敏感信息统一通过 `.env` 注入，仓库内不含任何真实密钥。

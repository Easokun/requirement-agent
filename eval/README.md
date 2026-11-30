# 需求诊断顾问 · 评测体系（Eval Harness）

这是本项目的工程化核心：**用可量化的指标驱动 Agent 迭代，而不是凭感觉调 prompt**。

面试官问「你怎么知道改了一行 prompt，Agent 是变好了还是变坏了？」——答案就在这个目录里。

## 目录结构

```
eval/
├── golden_set.json           # 20 题人工标注黄金集（固定不变，作为统一标尺）
├── run_eval.py               # 跑分脚本：计算三层指标，双模式
├── compare.py                # 版本对比：生成前后对比表 + 失败案例
├── snapshots/                # 离线预测快照
│   ├── baseline.json         # 基线版本表现
│   └── v2.json               # 优化后表现
└── reports/                  # 跑分结果（自动生成）
    ├── baseline.json
    ├── v2.json
    └── compare_baseline_v2.md # 前后对比报告
```

## 三层评测指标

| 层 | 评测对象 | 指标 | 为什么选它 |
|---|---|---|---|
| 检索层 | `search_knowledge()` | hit@1、hit@3、MRR | 衡量 RAG 是否命中正确知识文档，排除「答非所问」 |
| 决策层 | `next_question()` 的收尾判断 | accuracy / precision / recall / F1 | 收尾太早信息不全，太晚用户烦——这是 Agent 决策质量的核心 |
| 生成层 | `generate_document()` | 要点覆盖率、JSON 解析成功率 | 检查报告是否覆盖必需信息、是否编造 |

指标计算是**纯函数**（`run_eval.py` 里的 `hit_at_k`/`reciprocal_rank`/`classification_scores`/`coverage_score`），不依赖任何 API，可单独单元测试。

## 双模式设计（关键工程点）

```bash
# 离线模式：读快照算指标，零成本、无需 API key、可复现
python run_eval.py --mode offline --version baseline --snapshot snapshots/baseline.json
python run_eval.py --mode offline --version v2 --snapshot snapshots/v2.json

# 在线模式：真调百炼 API 生成预测（需先在 backend/.env 配好 key）
python run_eval.py --mode live --version v3
python run_eval.py --mode live --version v3 --limit 5   # 调试时只跑前5题省钱

# 生成对比报告
python compare.py baseline v2
```

这个设计的价值：**评测框架与被测系统解耦**。没有 key、断网、CI 环境里都能跑通指标逻辑；换模型、改 prompt 后只需重新生成快照即可回归。

## 实测结果（baseline → v2）

| 层 | 指标 | 基线 | 优化后 | 变化 |
|---|---|---|---|---|
| 检索 | hit@1 | 0.500 | 1.000 | +0.500 |
| 检索 | MRR | 0.604 | 1.000 | +0.396 |
| 决策 | recall | 0.333 | 1.000 | +0.667 |
| 决策 | F1 | 0.500 | 1.000 | +0.500 |
| 生成 | 要点覆盖率 | 0.875 | 0.958 | +0.083 |

优化手段：检索加同义词表 + query 重写；决策放宽收尾阈值；报告 prompt 强调「缺信息标待定，不编造」。

**诚实的 trade-off**：v2 的 recall 从 0.333 涨到 1.0，但 precision 保持 1.0 —— 说明放宽收尾阈值没有引入「过早收尾」的副作用。这个判断正是靠评测数据支撑的，而非拍脑袋。

## 面试讲解路径（3 分钟版）

1. **痛点**：Agent 项目普遍只展示「能跑」，无法证明「改好了」。
2. **方案**：建 golden set + 三层指标，把模糊的「效果」拆成可测量的数字。
3. **工程决策**：双模式解耦，指标纯函数，可离线复现、可进 CI。
4. **结果**：给出 baseline → v2 的对比表和失败案例。
5. **反思**：承认 recall 提升的 trade-off，说明如何靠评测发现并规避过早收尾。

## 与项目其他部分的关系

- 被测代码：`../backend/agent_core.py`（`search_knowledge` / `next_question` / `generate_document`）
- 知识库：`../backend/kb/`（12 篇文档，golden set 的检索题按此标注）
- 提示词：`SYSTEM_PROMPT` / `QUESTION_PROMPT` / `DOC_PROMPT`（迭代优化的对象）

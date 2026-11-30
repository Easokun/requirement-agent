#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
版本对比报告生成器

把两次 run_eval 的结果做成前后对比表，并标出每个指标的变化方向。
面试故事就来自这里：「我改了 X，命中率从 A 涨到 B，但要诚实说明 trade-off」。

用法：
    python compare.py baseline v2
    python compare.py baseline v2 --out reports/compare_baseline_v2.md
"""
import argparse
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def load_result(version):
    path = os.path.join(HERE, "reports", f"{version}.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def arrow(delta, higher_is_better=True):
    if abs(delta) < 1e-9:
        return "→ 持平"
    good = delta > 0 if higher_is_better else delta < 0
    return ("↑ 提升 " if good else "↓ 下降 ") + f"{abs(delta):.3f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("baseline")
    ap.add_argument("candidate")
    ap.add_argument("--out", help="输出 markdown 路径")
    args = ap.parse_args()

    base = load_result(args.baseline)
    cand = load_result(args.candidate)
    b, c = base["summary"], cand["summary"]

    rows = [
        ("检索", "hit@1", b["retrieval"]["hit@1"], c["retrieval"]["hit@1"], True),
        ("检索", "hit@3", b["retrieval"]["hit@3"], c["retrieval"]["hit@3"], True),
        ("检索", "MRR", b["retrieval"]["mrr"], c["retrieval"]["mrr"], True),
        ("决策", "accuracy", b["decision"]["accuracy"], c["decision"]["accuracy"], True),
        ("决策", "precision", b["decision"]["precision"], c["decision"]["precision"], True),
        ("决策", "recall", b["decision"]["recall"], c["decision"]["recall"], True),
        ("决策", "F1", b["decision"]["f1"], c["decision"]["f1"], True),
        ("生成", "要点覆盖率", b["generation"]["coverage"], c["generation"]["coverage"], True),
    ]

    lines = [
        "# Agent 版本对比报告",
        "",
        f"- 基线版本：`{args.baseline}`（{base['meta']['timestamp']}）",
        f"- 对比版本：`{args.candidate}`（{cand['meta']['timestamp']}）",
        f"- 评测集：golden_set v{base['meta']['golden_version']}，共 20 题",
        "",
        "| 层 | 指标 | 基线 | 新版本 | 变化 |",
        "|---|---|---|---|---|",
    ]
    for layer, name, bv, cv, hib in rows:
        lines.append(f"| {layer} | {name} | {bv:.3f} | {cv:.3f} | {arrow(cv - bv, hib)} |")

    lines += [
        "",
        "## 逐题失败案例（基线）",
        "",
        "面试官最爱问「哪题错了、为什么」。从 retrieval 明细里挑出基线未命中的题：",
        "",
    ]
    for r in base["details"]["retrieval"]:
        if r["hit@3"] == 0:
            lines.append(f"- **{r['id']}** `{r['query']}` → 期望 `{r['expected']}`，实际 `{', '.join(r['retrieved'])}`")

    lines += [
        "",
        "## 说明",
        "",
        "- 所有指标在固定 golden set 上计算，temperature=0，可复现。",
        "- live 模式调用百炼 API 会产生费用，offline 模式读快照零成本。",
        "- 指标提升不代表全面变好：需结合失败案例判断是否引入新问题（如过度收尾）。",
    ]

    text = "\n".join(lines)
    if args.out:
        out_path = args.out
    else:
        out_path = os.path.join(HERE, "reports", f"compare_{args.baseline}_{args.candidate}.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(text)
    print(text)
    print(f"\n报告已保存：{out_path}")


if __name__ == "__main__":
    main()

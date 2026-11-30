#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
需求诊断顾问 · 评测跑分脚本

设计要点（面试可讲）：
1. 双模式：live 真调 API 生成预测；offline 读快照算指标 —— 无 key 也能复现
2. 三层指标独立计算：retrieval(hit@k/MRR) / decision(准确率/精确率/召回率) / generation(要点覆盖+JSON解析)
3. 确定性：temperature=0 + 固定 golden set，同一版本多次跑结果稳定
4. 结果落盘为带版本号的 JSON，供 compare.py 做前后对比

用法：
    python run_eval.py --mode offline --version baseline        # 读快照跑基线
    python run_eval.py --mode live --version v2                 # 真调 API 跑新版本
    python run_eval.py --mode live --version v2 --limit 5       # 只跑前5题（省钱调试）
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
GOLDEN_PATH = os.path.join(HERE, "golden_set.json")


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ---------- 指标计算：纯函数，不依赖任何 API，可单测 ----------

def hit_at_k(expected_doc, retrieved_docs, k):
    """hit@k：前 k 条检索结果里是否命中预期文档"""
    return 1 if expected_doc in retrieved_docs[:k] else 0


def reciprocal_rank(expected_doc, retrieved_docs):
    """MRR 用的倒数排名：命中在第几位，取 1/rank；未命中为 0"""
    for rank, doc in enumerate(retrieved_docs, start=1):
        if doc == expected_doc:
            return 1.0 / rank
    return 0.0


def classification_scores(pairs):
    """二分类指标：pairs=[(expected_bool, predicted_bool)]"""
    tp = sum(1 for e, p in pairs if e and p)
    tn = sum(1 for e, p in pairs if not e and not p)
    fp = sum(1 for e, p in pairs if not e and p)
    fn = sum(1 for e, p in pairs if e and not p)
    total = len(pairs)
    accuracy = (tp + tn) / total if total else 0.0
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return {"accuracy": accuracy, "precision": precision, "recall": recall, "f1": f1,
            "tp": tp, "tn": tn, "fp": fp, "fn": fn}


def coverage_score(must_cover, report_text):
    """要点覆盖率：报告里出现了多少个必须覆盖的关键词"""
    if not must_cover:
        return 0.0
    text = report_text or ""
    hit = sum(1 for kw in must_cover if kw.lower() in text.lower())
    return hit / len(must_cover)


# ---------- 预测：offline 读快照 / live 真调 API ----------

def predict_offline(snapshot):
    """快照格式：{case_id: 预测结果}"""
    return snapshot.get("predictions", {})


def predict_live(cases, limit):
    """真调 API。导入放在函数内，让 offline 模式无需安装 langchain"""
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "backend"))
    import agent_core

    preds = {}
    selected = cases[:limit] if limit else cases
    for case in selected:
        cid = case["id"]
        layer = case["layer"]
        if layer == "retrieval":
            docs = agent_core.vector_store.similarity_search(case["query"], k=3)
            preds[cid] = {
                "retrieved": [os.path.basename(d.metadata.get("source", "")) for d in docs]
            }
        elif layer == "decision":
            result = agent_core.next_question(case["qa_text"])
            preds[cid] = {"done": result.get("done", False), "question": result.get("question", "")}
        elif layer == "generation":
            report = agent_core.generate_document(
                None, "eval-thread", extra_answers=case["answers"]
            )
            preds[cid] = {"report": report}
        print(f"  [{cid}] {layer} done")
    return preds


# ---------- 汇总评分 ----------

def evaluate(golden, preds):
    cases = golden["cases"]
    retrieval_rows, decision_pairs, generation_rows = [], [], []

    for case in cases:
        cid, layer = case["id"], case["layer"]
        pred = preds.get(cid, {})
        if layer == "retrieval":
            retrieved = pred.get("retrieved", [])
            expected = case["expected_doc"]
            retrieval_rows.append({
                "id": cid, "query": case["query"], "expected": expected,
                "retrieved": retrieved,
                "hit@1": hit_at_k(expected, retrieved, 1),
                "hit@3": hit_at_k(expected, retrieved, 3),
                "rr": reciprocal_rank(expected, retrieved),
            })
        elif layer == "decision":
            decision_pairs.append((case["expected_done"], bool(pred.get("done", False))))
        elif layer == "generation":
            coverage = coverage_score(case["must_cover"], pred.get("report", ""))
            generation_rows.append({
                "id": cid, "must_cover": case["must_cover"], "coverage": coverage,
            })

    n = len(retrieval_rows)
    summary = {
        "retrieval": {
            "hit@1": sum(r["hit@1"] for r in retrieval_rows) / n if n else 0,
            "hit@3": sum(r["hit@3"] for r in retrieval_rows) / n if n else 0,
            "mrr": sum(r["rr"] for r in retrieval_rows) / n if n else 0,
        },
        "decision": classification_scores(decision_pairs),
        "generation": {
            "coverage": sum(r["coverage"] for r in generation_rows) / len(generation_rows) if generation_rows else 0,
        },
    }
    return {"summary": summary, "details": {"retrieval": retrieval_rows, "generation": generation_rows}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["offline", "live"], default="offline")
    ap.add_argument("--version", required=True, help="版本号，如 baseline / v2")
    ap.add_argument("--snapshot", help="offline 模式的快照文件路径")
    ap.add_argument("--limit", type=int, default=0, help="live 模式只跑前 N 题")
    args = ap.parse_args()

    golden = load_json(GOLDEN_PATH)
    if args.mode == "offline":
        if not args.snapshot:
            ap.error("offline 模式必须指定 --snapshot")
        preds = predict_offline(load_json(args.snapshot))
    else:
        print("live 模式：调用百炼 API 生成预测...")
        preds = predict_live(golden["cases"], args.limit)

    result = evaluate(golden, preds)
    result["meta"] = {
        "version": args.version,
        "mode": args.mode,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "golden_version": golden["meta"]["version"],
    }
    out_path = os.path.join(HERE, "reports", f"{args.version}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    s = result["summary"]
    print(f"\n=== 版本 {args.version} ({args.mode}) ===")
    print(f"检索  hit@1={s['retrieval']['hit@1']:.3f}  hit@3={s['retrieval']['hit@3']:.3f}  MRR={s['retrieval']['mrr']:.3f}")
    print(f"决策  acc={s['decision']['accuracy']:.3f}  precision={s['decision']['precision']:.3f}  recall={s['decision']['recall']:.3f}")
    print(f"生成  要点覆盖率={s['generation']['coverage']:.3f}")
    print(f"结果已保存：{out_path}")


if __name__ == "__main__":
    main()

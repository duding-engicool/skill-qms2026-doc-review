#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
coverage_matrix.py —— 条款覆盖矩阵（工作底稿）

把“标准条款”和“受审文件章节”做文本相似度匹配，输出两样东西：
  1. CSV 工作底稿：每条款一行，列出最可能的承载章节，供审核员逐条确认；
  2. MD 汇总：按章统计“有候选 / 无候选”，无候选的条款大概率是未覆盖。

本脚本只给候选，不下结论；状态列留空由审核员或 AI 判定。

用法：
  python scripts/coverage_matrix.py --docs assets/doc_index.json --out-prefix assets/coverage
  python scripts/coverage_matrix.py --chapter 8 --min-score 0.12 --top 3
"""

import argparse
import csv
import json
import re
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
KB = SKILL / "references" / "clauses.json"

PUNCT = re.compile(r"[^\u4e00-\u9fa5A-Za-z0-9]")


def grams(text, n=3):
    t = PUNCT.sub("", text).lower()
    return {t[i:i + n] for i in range(max(0, len(t) - n + 1))} if len(t) >= n else {t}


def score(a, b):
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / ((len(a) ** 0.5) * (len(b) ** 0.5)) if inter else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", default="assets/doc_index.json")
    ap.add_argument("--out-prefix", default="assets/coverage")
    ap.add_argument("--chapter")
    ap.add_argument("--min-score", type=float, default=0.10)
    ap.add_argument("--top", type=int, default=3)
    ap.add_argument("--high", type=float, default=0.35, help="高置信阈值，低于此值提示人工核查")
    ap.add_argument("--include-terms", action="store_true", help="把第1-3章也纳入矩阵")
    args = ap.parse_args()

    kb = json.loads(KB.read_text(encoding="utf-8"))
    docs = json.loads(Path(args.docs).read_text(encoding="utf-8"))["docs"]

    secs = []
    for d in docs:
        for s in d["sections"]:
            txt = s["text"].strip()
            if len(txt) < 20:
                continue
            secs.append({
                "doc_id": d["id"], "doc_name": d["name"], "level": d["level"],
                "heading": s["heading"], "page": s["page"],
                "g": grams(txt + s["heading"]),
                "len": len(txt),
            })

    chapters = ["4", "5", "6", "7", "8", "9", "10"] if not args.include_terms else \
        [str(i) for i in range(1, 11)]
    if args.chapter:
        chapters = [args.chapter]

    rows, no_hit, low = [], [], []
    for c in kb["clauses"]:
        if c["chapter"] not in chapters:
            continue
        # 父条目无正文，跳过（由子条款覆盖）
        if not c["text"].strip():
            continue
        cg = grams(c["title"] + c["title"] + c["text"])
        ranked = sorted(((score(cg, s["g"]), s) for s in secs), key=lambda x: -x[0])
        hits = [(sc, s) for sc, s in ranked if sc >= args.min_score][:args.top]
        row = {
            "条款": c["no"], "条款标题": c["title"], "判定状态": "",
            "建议级别": "", "证据摘录": "", "缺口说明": "", "责任部门": "", "备注": "",
        }
        for i in range(args.top):
            if i < len(hits):
                sc, s = hits[i]
                row[f"候选{i+1}"] = f"{s['doc_id']}｜{s['heading'][:40]}｜P{s['page'] or '-'}｜匹配{sc:.2f}"
            else:
                row[f"候选{i+1}"] = ""
        rows.append(row)
        best = ranked[0][0] if ranked else 0.0
        if not hits:
            no_hit.append(c)
        if best < args.high:
            low.append((c, best))

    prefix = Path(args.out_prefix)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    csv_path = prefix.with_suffix(".csv")
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["条款"])
        w.writeheader()
        w.writerows(rows)

    md = ["# 条款覆盖矩阵（工作底稿）", "",
          f"- 受审文件：{len(docs)} 份，章节 {len(secs)} 个",
          f"- 参与匹配条款：{len(rows)} 条（父条目已排除，由子条款覆盖）",
          f"- 匹配阈值：{args.min_score}，每条款取前 {args.top} 个候选", "",
          "> 候选仅为文本相似度结果，**不是判定依据**；须逐条打开文件核对原文后再填状态。", "",
          f"- 高置信阈值：{args.high}（低于此值视为需要人工核查）", "",
          "## 按章统计", "", "| 章 | 条款数 | 高置信 | 需人工核查 |", "|---|---|---|---|"]
    lowset = {c["no"] for c, _ in low}
    for ch in chapters:
        tot = sum(1 for r in rows if r["条款"].split(".")[0] == ch)
        lo = sum(1 for r in rows if r["条款"].split(".")[0] == ch and r["条款"] in lowset)
        md.append(f"| {ch} | {tot} | {tot - lo} | {lo} |")
    if low:
        md += ["", "## 需人工核查的条款（低置信或无候选）", "",
               "| 条款 | 标题 | 最佳匹配分 | 说明 |", "|---|---|---|---|"]
        for c, sc in low:
            md.append(f"| {c['no']} | {c['title']} | {sc:.2f} | {'无候选' if sc < args.min_score else '疑似匹配，需打开核对'} |")
        md += ["", "> 低分不代表未覆盖：可能是措辞差异，也可能是文件确实没写。两种情形都必须人工打开文件确认后再定状态。"]
    prefix.with_suffix(".md").write_text("\n".join(md), encoding="utf-8")

    print(f"✓ {csv_path}（{len(rows)} 行）")
    print(f"✓ {prefix.with_suffix('.md')}")
    print(f"需人工核查 {len(low)} 条（其中无候选 {len(no_hit)} 条）：{'、'.join(c['no'] for c,_ in low) or '无'}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
consistency_check.py —— 文件间一致性核查（机械可查的部分）

只做三类可自动化的检查，避免误判：
  1. 引用完整性：文件里提到的 QM/QP/WI/QR 编号，是否真实存在（防“引用了不存在的文件”）
  2. 术语混用：同一文件内混用同义术语（供方/供应商、不合格输出/不合格品…）
  3. 条款号引用：文件明确引用的标准条款号，是否为本版存在的条款号

用法：
  python scripts/consistency_check.py --docs assets/doc_index.json
  python scripts/consistency_check.py --docs assets/doc_index.json --json
"""

import argparse
import json
import re
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
KB = SKILL / "references" / "clauses.json"

DOC_ID_RE = re.compile(r"\b(QM|QP|WI|QR)[-_][A-Za-z0-9\-]{1,12}", re.I)
# 仅抓“见/按/依据/参照/符合 + 条款号”的明确引用，避免把尺寸、百分比误判
CLAUSE_REF_RE = re.compile(r"(?:见|按|依据|参照|符合|遵循)\s*(?:本文件)?\s*([4-9]|10)(\.[0-9]+(?:\.[0-9]+){0,2})")

TERM_PAIRS = [
    ("供方", "供应商"),
    ("不合格输出", "不合格品"),
    ("外部供方", "外协厂"),
    ("岗位", "职位"),
    ("质量手册", "品质手册"),
]


def load_kb_nos():
    kb = json.loads(KB.read_text(encoding="utf-8"))
    return {c["no"] for c in kb["clauses"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", default="assets/doc_index.json")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    docs = json.loads(Path(args.docs).read_text(encoding="utf-8"))["docs"]
    known_ids = {d["id"].upper() for d in docs}
    kb_nos = load_kb_nos()

    issues = []
    for d in docs:
        text = "\n".join(s["text"] + "\n" + s["heading"] for s in d["sections"])
        refs = {m.group(0).upper() for m in DOC_ID_RE.finditer(text)}
        refs.discard(d["id"].upper())

        for r in sorted(refs):
            if r not in known_ids and not any(k.startswith(r) for k in known_ids):
                issues.append({"type": "引用缺失", "doc": d["id"],
                               "detail": f"引用了 {r}，但受审文件清单中无此文件"})

        for a, b in TERM_PAIRS:
            if a in text and b in text:
                issues.append({"type": "术语混用", "doc": d["id"],
                               "detail": f"同时使用“{a}”与“{b}”，建议统一"})

        for m in CLAUSE_REF_RE.finditer(text):
            no = m.group(1) + m.group(2)
            if no not in kb_nos:
                issues.append({"type": "条款引用存疑", "doc": d["id"],
                               "detail": f"引用了 {no}，本版标准无此条款号（可能沿用 2015 版旧编号）"})

    if args.json:
        print(json.dumps(issues, ensure_ascii=False, indent=1))
    else:
        print(f"受审文件 {len(docs)} 份｜发现问题 {len(issues)} 条\n")
        if not issues:
            print("未发现可自动化识别的一致性问题（仍须人工核查职责、流程冲突等实质一致性）。")
        for i in issues:
            print(f"[{i['type']}] {i['doc']}：{i['detail']}")
        print("\n提示：本脚本只覆盖可机械判断的三类问题；职责冲突、流程矛盾、接口缺失须人工比对。")


if __name__ == "__main__":
    main()

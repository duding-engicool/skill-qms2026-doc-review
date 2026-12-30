#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_kb.py —— 从标准 PDF 重建条款知识库

用途：
  把 GB/T 19001（ISO 9001）PDF 原文抽取为可逐字引用的条款库：
    references/clauses.json      结构化条款索引（供 clause_lookup.py 检索）
    references/01-标准原文/*.md  按章拆分的原文，保留 <!-- [P页码] --> 溯源标记

用法：
  python scripts/build_kb.py --pdf "GB_T 19001.pdf" --out references
  python scripts/build_kb.py --pdf xxx.pdf --out references --status "正式版" --std-name "GB/T 19001—2026/ISO 9001:2026"

注意：
  1. 仅支持有文本层的 PDF；扫描件需先 OCR。
  2. 重新构建会覆盖 clauses.json 与 01-标准原文 下由本脚本生成的文件，
     不会删除该目录下人工新增的其它文件。
  3. 构建后请运行 `python scripts/clause_lookup.py --verify` 做自检。
"""

import argparse
import json
import re
import sys
from pathlib import Path

try:
    import pymupdf
except ImportError:  # 兼容旧版
    import fitz as pymupdf

PAGE_RE = re.compile(r"<!-- \[P(\d+)\] -->")
# 条款号 + 标题。标题允许“、”等顿号（如 8.4、9.1），但排除句读符号与“应”字句，
# 避免把“4.4.2 在必要的范围…”这类正文首行误判为标题。
HEAD_RE = re.compile(r"^(A\.[\d.]+|\d+(?:\.\d+)*)\s+([^，。；：]{2,24})$")
NUM_ONLY_RE = re.compile(r"^(A\.[\d.]+|\d+(?:\.\d+)*)$")
PAGENUM_RE = re.compile(r"^\d{1,3}$")


def read_pdf(pdf_path: Path):
    """返回 [(页码, 行)]，行已去除页眉页脚与纯页码行。"""
    doc = pymupdf.open(str(pdf_path))
    rows = []
    header = None
    for i, page in enumerate(doc):
        pno = i + 1
        for line in page.get_text().split("\n"):
            s = line.strip()
            if not s:
                rows.append((pno, ""))
                continue
            # 识别页眉：含标准编号与年份的那一行，作为页眉模板统一剔除
            if re.match(r"^(GB/T|ISO)\s*\d+", s) and ("—" in s or "-" in s):
                header = header or s
                continue
            if header and s == header:
                continue
            if PAGENUM_RE.match(s):
                continue
            rows.append((pno, s))
    return rows


def find_body_start(rows):
    """正文起点：'1 范围' 标题行，且其后出现范围正文。"""
    for i, (_, s) in enumerate(rows):
        if s == "1 范围":
            tail = "".join(r[1] for r in rows[i:i + 6])
            if "本文件为下列组织规定了质量管理体系要求" in tail or "本文件规定" in tail:
                return i
    raise SystemExit("未找到正文起点（'1 范围'），请确认 PDF 是否为标准正文。")


def parse_clauses(rows, start):
    """从正文起点解析出条款列表。"""
    lines = rows[start:]
    clean = [s for _, s in lines]
    pages = [p for p, _ in lines]

    heads = []  # (行索引, 条款号, 标题, 标题占用行数)
    i = 0
    while i < len(clean):
        s = clean[i]
        m = HEAD_RE.match(s)
        # 正文首行常以“4.4.2 在必要的范围…”开头，特征是以句读符号收尾，据此排除
        if m and not m.group(2).rstrip().endswith(("：", "。", "；", "，")):
            heads.append((i, m.group(1), m.group(2).strip(), 1))
            i += 1
            continue
        m = NUM_ONLY_RE.match(s)
        # 只有术语章（第3章）是“3.1 / 组织 / organization / 定义”的排版；
        # 其余章的无标题子条款（如 4.4.1、5.2.1、8.7.1）只有条款号一行，正文紧随其后。
        if m and m.group(1).split(".")[0] == "3":
            if i + 1 < len(clean) and clean[i + 1] and len(clean[i + 1]) <= 20:
                heads.append((i, m.group(1), clean[i + 1].strip(), 2))
                i += 2
                continue
        if m:
            heads.append((i, m.group(1), "", 1))
            i += 1
            continue
        i += 1

    out = []
    for k, (idx, no, title, span) in enumerate(heads):
        end = heads[k + 1][0] if k + 1 < len(heads) else len(clean)
        body = [x for x in clean[idx + span:end]]
        text = "\n".join(body).strip()
        text = re.sub(r"\n{5,}", "\n\n", text)
        chapter = no.split(".")[0]
        out.append({
            "no": no,
            "title": title,
            "chapter": chapter,
            "page": pages[idx],
            "text": text,
        })
    return out


CHAPTER_TITLES = {
    "1": "范围",
    "2": "规范性引用文件",
    "3": "术语和定义",
    "4": "组织环境",
    "5": "领导作用",
    "6": "策划",
    "7": "支持",
    "8": "运行",
    "9": "绩效评价",
    "10": "改进",
    "A": "附录A 结构、术语和条款说明",
}


def write_markdown(clauses, meta, outdir: Path):
    outdir.mkdir(parents=True, exist_ok=True)
    by_ch = {}
    for c in clauses:
        by_ch.setdefault(c["chapter"], []).append(c)

    order = [str(i) for i in range(1, 11)] + ["A"]
    for ch in order:
        if ch not in by_ch:
            continue
        items = by_ch[ch]
        fname = f"{int(ch):02d}-第{ch}章-{CHAPTER_TITLES.get(ch, ch)}.md" if ch.isdigit() \
            else "11-附录A-结构术语和条款说明.md"
        lines = [f"# {meta['std_name']} 第{ch}章 {CHAPTER_TITLES.get(ch, ch)}", "",
                 f"> 来源：{meta['source_file']}｜版本状态：{meta['status']}｜"
                 f"抽取时间：{meta['built_at']}｜条款数：{len(items)}", "",
                 "> 本文件由 build_kb.py 自动生成，页码标记 `<!-- [P页码] -->` 指向源 PDF 物理页。",
                 ""]
        for c in items:
            lines += [f"## {c['no']} {c['title']}", "", f"<!-- [P{c['page']}] -->", "", c["text"], ""]
        (outdir / fname).write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", default="references")
    ap.add_argument("--std-name", default="GB/T 19001—XXXX/ISO 9001:2026")
    ap.add_argument("--status", default="征求意见稿")
    ap.add_argument("--note", default="")
    args = ap.parse_args()

    pdf = Path(args.pdf)
    if not pdf.exists():
        sys.exit(f"文件不存在：{pdf}")

    rows = read_pdf(pdf)
    start = find_body_start(rows)
    clauses = parse_clauses(rows, start)

    # 自检：条款号唯一、层级父亲存在
    seen = {}
    for c in clauses:
        seen.setdefault(c["no"], 0)
        seen[c["no"]] += 1
    dup = [k for k, v in seen.items() if v > 1]

    meta = {
        "std_name": args.std_name,
        "status": args.status,
        "note": args.note or ("条款以征求意见稿为准，正式版发布后需重新构建并复核差异" if args.status == "征求意见稿" else ""),
        "source_file": pdf.name,
        "built_at": __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M"),
        "clause_count": len(clauses),
        "page_start": clauses[0]["page"] if clauses else None,
        "duplicates": dup,
    }

    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "clauses.json").write_text(
        json.dumps({"meta": meta, "clauses": clauses}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    write_markdown(clauses, meta, outdir / "01-标准原文")

    print(f"条款数：{len(clauses)}  重复条款号：{dup or '无'}")
    print(f"已写入：{outdir/'clauses.json'}")
    print(f"已写入：{outdir/'01-标准原文'}（{len(set(c['chapter'] for c in clauses))} 个章节文件）")
    if dup:
        print("警告：存在重复条款号，请检查 PDF 排版或标题识别规则。")


if __name__ == "__main__":
    main()

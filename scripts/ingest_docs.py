#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ingest_docs.py —— 受审体系文件解析

把 docx / pdf 拆成“章节级”索引，供覆盖矩阵与条款定位使用。
不做判定，只做结构化：文件 → 章节 → 文本 + 页码。

用法：
  python scripts/ingest_docs.py --docs QM-001质量手册.docx QP-01文件控制程序.docx
  python scripts/ingest_docs.py --dir ./受审文件 --out assets/doc_index.json
  python scripts/ingest_docs.py --docs a.docx --level 一级

输出 assets/doc_index.json：
{
 "docs": [
   {"id":"QM-001","name":"质量手册","level":"一级","file":"...","sections":[
      {"seq":1,"heading":"4.1 理解组织及其环境","level":2,"page":5,"text":"……","clause_hints":["4.1"]}
   ]}
 ]
}
"""

import argparse
import json
import re
import sys
from pathlib import Path

SUPPORTED = {".docx", ".pdf"}
CLAUSE_HINT_RE = re.compile(r"(?<![\d.])((?:A\.)?\d+(?:\.\d+){0,3})(?![\d.])")
CH_HEAD_RE = re.compile(r"^第[一二三四五六七八九十百]+[章节]|^附\s*录|^[A-Z]\.\d")


def guess_level(name: str, text_head: str) -> str:
    s = name + " " + text_head[:200]
    if re.search(r"手册|manual", s, re.I):
        return "一级"
    if re.search(r"程序|procedure|QP", s, re.I):
        return "二级"
    if re.search(r"作业指导|指导书|规范|WI|SOP", s, re.I):
        return "三级"
    if re.search(r"表单|记录|表格|QR|form|record", s, re.I):
        return "四级"
    return "未分类"


def guess_id(name: str) -> str:
    m = re.search(r"(QM|QP|WI|QR|Q/)[-_]?[A-Za-z0-9\-]+", name, re.I)
    if m:
        return m.group(0).upper()
    stem = Path(name).stem
    return stem[:24]


def parse_docx(path: Path):
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    from docx.oxml.ns import qn

    doc = Document(str(path))
    sections, cur, seq = [], None, 0

    def is_heading(p):
        st = (p.style.name if p.style is not None else "") or ""
        return bool(re.search(r"Heading|标题|Title", st, re.I))

    def new_section(title, level):
        nonlocal seq
        seq += 1
        cur = {"seq": seq, "heading": title, "level": level, "page": None,
               "text": "", "clause_hints": []}
        sections.append(cur)
        return cur

    # 按文档真实顺序遍历段落与表格，保证表格落在其所在章节
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            para = Paragraph(child, doc)
            t = para.text.strip()
            if not t:
                continue
            if is_heading(para):
                cur = new_section(t, 1)
            else:
                if cur is None:
                    cur = new_section("（正文开头）", 0)
                cur["text"] += t + "\n"
        elif child.tag == qn("w:tbl"):
            tb = Table(child, doc)
            rows = []
            for r in tb.rows:
                cells = [c.text.strip().replace("\n", " ") for c in r.cells]
                if any(cells):
                    rows.append(" | ".join(cells))
            if rows:
                if cur is None:
                    cur = new_section("（表格）", 0)
                cur["text"] += "\n[表格]\n" + "\n".join(rows) + "\n"

    head_text = " ".join(p.text for p in doc.paragraphs[:30])
    return sections, head_text


def parse_pdf(path: Path):
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    d = fitz.open(str(path))
    sections, cur, seq = [], None, 0
    head_text = ""
    for pno, page in enumerate(d, 1):
        lines = [l.strip() for l in page.get_text().split("\n") if l.strip()]
        if pno <= 2:
            head_text += " ".join(lines)
        for l in lines:
            looks_head = (len(l) <= 30 and
                          (re.match(r"^\d+(\.\d+)*\s+\S", l) or CH_HEAD_RE.match(l)) and
                          not l.endswith(("。", "；", "，", "：")))
            if looks_head:
                seq += 1
                cur = {"seq": seq, "heading": l, "level": l.count(".") + 1, "page": pno,
                       "text": "", "clause_hints": []}
                sections.append(cur)
            else:
                if cur is None:
                    seq += 1
                    cur = {"seq": seq, "heading": "（正文开头）", "level": 0, "page": pno,
                           "text": "", "clause_hints": []}
                    sections.append(cur)
                cur["text"] += l + "\n"
    return sections, head_text


def attach_hints(sections):
    for s in sections:
        no = re.match(r"^((?:A\.)?\d+(?:\.\d+)*)", s["heading"])
        if no:
            s["clause_hints"] = [no.group(1)]
        else:
            s["clause_hints"] = []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", nargs="*", default=[])
    ap.add_argument("--dir")
    ap.add_argument("--out", default="assets/doc_index.json")
    ap.add_argument("--level", help="强制指定层级：一级/二级/三级/四级")
    args = ap.parse_args()

    files = [Path(p) for p in args.docs]
    if args.dir:
        files += [p for p in sorted(Path(args.dir).iterdir()) if p.suffix.lower() in SUPPORTED]
    files = [p for p in files if p.exists() and p.suffix.lower() in SUPPORTED]
    if not files:
        sys.exit("没有可解析的文件（支持 .docx / .pdf）。")

    docs = []
    for f in files:
        try:
            if f.suffix.lower() == ".docx":
                sections, head = parse_docx(f)
            else:
                sections, head = parse_pdf(f)
        except Exception as e:
            print(f"跳过 {f.name}：{e}")
            continue
        attach_hints(sections)
        docs.append({
            "id": guess_id(f.name),
            "name": f.stem,
            "level": args.level or guess_level(f.name, head),
            "file": str(f),
            "section_count": len(sections),
            "sections": sections,
        })
        print(f"✓ {f.name}｜{len(sections)} 个章节｜层级 {docs[-1]['level']}")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps({"docs": docs}, ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(d["section_count"] for d in docs)
    print(f"\n已写入 {args.out}：{len(docs)} 份文件，{total} 个章节。")


if __name__ == "__main__":
    main()

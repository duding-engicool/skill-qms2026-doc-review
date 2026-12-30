#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
clause_lookup.py —— 条款原文检索（防编造闸门）

任何引用标准条款的动作，都必须先经过本脚本取得原文；条款号不存在时脚本拒绝输出内容。

用法：
  python scripts/clause_lookup.py --clause 4.1             # 单条款原文
  python scripts/clause_lookup.py --clause 8.5.1 --max 0   # 不截断（--max 0）
  python scripts/clause_lookup.py --chapter 8              # 整章条款清单
  python scripts/clause_lookup.py --list                   # 全部条款号与标题
  python scripts/clause_lookup.py --requirements 7.1.5.2   # 只抽“应”要求句，供检查表使用
  python scripts/clause_lookup.py --search 气候变化         # 关键词检索条款
  python scripts/clause_lookup.py --json --clause 4.1      # JSON 输出
  python scripts/clause_lookup.py --verify                 # 自检知识库完整性

退出码：
  0  条款存在，正常输出
  1  条款号不存在 / 参数错误（仅给出相近条款，不给任何条款内容）
"""

import argparse
import json
import re
import sys
from pathlib import Path

KB_PATH = Path(__file__).resolve().parent.parent / "references" / "clauses.json"


def load_kb():
    if not KB_PATH.exists():
        sys.exit(f"知识库缺失：{KB_PATH}\n请先运行 scripts/build_kb.py 构建。")
    return json.loads(KB_PATH.read_text(encoding="utf-8"))


def norm(no: str) -> str:
    return no.strip().upper().replace("Ａ", "A").rstrip("．.")


def find(clauses, no):
    no = norm(no)
    for c in clauses:
        if norm(c["no"]) == no:
            return c
    return None


def suggestions(clauses, no):
    """给出父条款、同级条款、子条款，供用户纠正条款号。"""
    parts = no.split(".")
    parent = ".".join(parts[:-1]) if len(parts) > 1 else None
    out = {"parent": None, "siblings": [], "children": [], "similar": []}
    if parent:
        p = find(clauses, parent)
        if p:
            out["parent"] = {"no": p["no"], "title": p["title"]}
        out["siblings"] = [{"no": c["no"], "title": c["title"]} for c in clauses
                           if c["no"].startswith(parent + ".")]
    out["children"] = [{"no": c["no"], "title": c["title"]} for c in clauses
                       if c["no"].startswith(no + ".")]
    # 模糊相近：共同前缀 / 编辑距离
    for c in clauses:
        if _similar(no, norm(c["no"])) and {"no": c["no"], "title": c["title"]} not in out["siblings"]:
            out["similar"].append({"no": c["no"], "title": c["title"]})
    out["similar"] = out["similar"][:6]
    return out


def _similar(a, b):
    if a == b:
        return True
    if a.replace(".", "") == b.replace(".", ""):
        return True
    # 前缀相同且长度差不大
    n = min(len(a), len(b))
    same = sum(1 for i in range(n) if a[i] == b[i])
    return same >= max(2, n - 1)


def requirement_sentences(text):
    """抽取含“应”的要求句（含其后的 a)b)c) 分项），供生成检查表。"""
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    items, cur = [], None
    for l in lines:
        if l.startswith("注") or l.startswith("示例"):
            if cur:
                items.append(cur)
                cur = None
            continue
        if re.match(r"^[a-z）\)]\s*|^[a-z]\)", l) or re.match(r"^\d+\)", l):
            if cur:
                cur["sub"].append(l)
                continue
        if "应" in l:
            if cur:
                items.append(cur)
            cur = {"text": l, "sub": []}
        else:
            if cur:
                cur["sub"].append(l)
            else:
                items.append({"text": l, "sub": []})
    if cur:
        items.append(cur)
    return [i for i in items if "应" in i["text"] or i["sub"]]


def print_source_note(meta):
    print(f"【来源】{meta['std_name']}（{meta['status']}）")
    if meta.get("note"):
        print(f"【版本提示】{meta['note']}")
    print()


def main():
    ap = argparse.ArgumentParser(description="条款原文检索（防编造闸门）")
    ap.add_argument("--clause")
    ap.add_argument("--chapter")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--requirements", metavar="CLAUSE")
    ap.add_argument("--search")
    ap.add_argument("--max", type=int, default=0, help="正文截断字符数，0 为不截断")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()

    kb = load_kb()
    clauses, meta = kb["clauses"], kb["meta"]

    if args.verify:
        issues = []
        dup = [c["no"] for c in clauses if [x["no"] for x in clauses].count(c["no"]) > 1]
        if dup:
            issues.append(f"重复条款号：{sorted(set(dup))}")
        for c in clauses:
            parts = c["no"].split(".")
            if len(parts) > 1:
                parent = ".".join(parts[:-1])
                if parent != "A" and not find(clauses, parent):
                    issues.append(f"{c['no']} 的父条款 {parent} 不存在")
        empties = [c["no"] for c in clauses if not c["text"].strip()]
        print(f"条款总数：{len(clauses)}｜章节数：{len(set(c['chapter'] for c in clauses))}")
        print(f"无正文条款（父条目，属正常）：{len(empties)} -> {'、'.join(empties)}")
        print(f"自检结果：{'通过' if not issues else '发现问题'}")
        for i in issues:
            print(" -", i)
        sys.exit(0 if not issues else 1)

    if args.list or (args.chapter and not args.json):
        items = clauses if args.list else [c for c in clauses if c["chapter"] == str(args.chapter).lstrip("0")]
        items = [c for c in clauses if c["chapter"] == str(args.chapter)] if args.chapter else items
        if not items:
            print(f"章节不存在：{args.chapter}，可用章节：{sorted(set(c['chapter'] for c in clauses))}")
            sys.exit(1)
        print_source_note(meta)
        for c in items:
            t = f" {c['title']}" if c["title"] else ""
            print(f"{c['no']:<8}{t}  (P{c['page']})")
        sys.exit(0)

    if args.search:
        hits = [c for c in clauses if args.search in c["text"] or args.search in c["title"]]
        print_source_note(meta)
        if not hits:
            print(f"未检索到包含“{args.search}”的条款。")
            sys.exit(1)
        for c in hits:
            t = f" {c['title']}" if c["title"] else ""
            print(f"{c['no']}{t}  (P{c['page']})")
        sys.exit(0)

    target = args.requirements or args.clause
    if not target:
        ap.print_help()
        sys.exit(1)

    c = find(clauses, target)
    if not c:
        print(f"条款号校验未通过：{target} 不存在于 {meta['std_name']}。已拒绝输出该条款内容。\n")
        s = suggestions(clauses, norm(target))
        if s["parent"]:
            print(f"父条款：{s['parent']['no']} {s['parent']['title']}")
        if s["siblings"]:
            print("同级条款：" + "；".join(f"{x['no']} {x['title']}" for x in s["siblings"][:10]))
        if s["children"]:
            print("下级条款：" + "；".join(f"{x['no']} {x['title']}" for x in s["children"][:10]))
        if s["similar"]:
            print("相近条款：" + "；".join(f"{x['no']} {x['title']}" for x in s["similar"]))
        print("\n处理要求：不得猜测该条款内容，须向用户核实条款号后重新检索。")
        sys.exit(1)

    body = c["text"]
    if args.max and len(body) > args.max:
        body = body[:args.max] + "……（已截断，用 --max 0 查看全文）"

    if args.json:
        print(json.dumps({"meta": {k: meta[k] for k in ("std_name", "status", "note")},
                          "clause": dict(c), "text": body,
                          "requirement_sentences": requirement_sentences(c["text"])},
                         ensure_ascii=False, indent=1))
        sys.exit(0)

    print_source_note(meta)
    print(f"## {c['no']}{(' ' + c['title']) if c['title'] else ''}")
    print(f"<!-- 源 PDF 第 {c['page']} 页 -->\n")
    print(body if body else "（本条为章/节父条目，无独立正文，要求见其下级条款）")

    if args.requirements:
        print("\n### 本条“应”要求（可直接作为检查点）")
        for i, s in enumerate(requirement_sentences(c["text"]), 1):
            print(f"{i}. {s['text']}")
            for sub in s["sub"]:
                print(f"   {sub}")


if __name__ == "__main__":
    main()

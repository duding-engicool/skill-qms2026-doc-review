#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
audit_record.py —— 审核记录管理

统一维护 assets/audit_data.json（报告的唯一数据源）。

子命令：
  init        初始化审核项目（预填 4–10 章全部条款，状态为空=待判）
  scope       设定/变更审核范围模式（full 全量 / priority 重点文件 / sample 抽样）
  add-doc     登记受审文件
  set         写入/更新单条款判定
  list        列出记录（可按状态、章节过滤）
  stats       统计覆盖率、符合率、不符合项分布
  conclusion  写入结论（可 --auto 按分级规则自动给建议）
  import-csv  从覆盖矩阵 CSV 批量导入判定
  export-csv  导出 CSV（供 Excel）

示例：
  python scripts/audit_record.py init --audit-id FA-2026-001 --org "某某机械" \
      --scope "精密机加工产品；生产部、质量部、技术部；单一厂区" --auditor "张工"
  python scripts/audit_record.py add-doc --id QM-001 --name 质量手册 --level 一级 --version A/0
  python scripts/audit_record.py set --clause 4.1 --status 部分符合 --doc-ref "QM-001 §4.1" \
      --excerpt "手册仅描述外部环境，未提及气候变化" --gap "未确定气候变化是否为相关因素" \
      --severity minor --owner 质量部
"""

import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
KB = SKILL / "references" / "clauses.json"
DATA = Path("assets/audit_data.json")

STATUSES = ["", "符合", "部分符合", "不符合", "未覆盖", "不适用"]
SEV = ["", "major", "minor", "observation"]
MODES = ["", "full", "priority", "sample"]
MODE_CN = {"full": "全量审核", "priority": "重点文件审核", "sample": "抽样审核", "": "未设定"}
MODE_HINT = {
    "full": "全部受审文件 × 4—10 章全部条款，分批推进，逐批出具阶段报告",
    "priority": "手册 + 核心程序（约 6—8 份）全条款审核，其余文件列入后续批次",
    "sample": "按用户指定文件或过程抽样，仅对抽样范围出结论",
}


def load_kb():
    return json.loads(KB.read_text(encoding="utf-8"))["clauses"]


def load():
    if not DATA.exists():
        sys.exit(f"记录文件不存在：{DATA}\n请先执行 init。")
    return json.loads(DATA.read_text(encoding="utf-8"))


def save(d):
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def next_nc(d):
    n = len([x for x in d["findings"] if x.get("nc_id")]) + 1
    return f"NC-{n:02d}"


def find_f(d, clause):
    for f in d["findings"]:
        if f["clause"] == clause:
            return f
    return None


def cmd_init(a):
    kb = load_kb()
    if a.mode and a.mode not in MODES:
        sys.exit("审核范围模式非法：full / priority / sample")
    meta = {
        "audit_id": a.audit_id or f"FA-{date.today():%Y}-001",
        "org": a.org or "",
        "scope": a.scope or "",
        "std": a.std,
        "audit_type": "文件审核",
        "auditor": a.auditor or "",
        "reviewer": a.reviewer or "",
        "date": a.date,
        "audit_mode": a.mode or "",
        "audit_mode_note": a.mode_note or "",
        "doc_set": [],
    }
    findings = [{
        "clause": c["no"], "title": c["title"], "status": "",
        "doc_ref": "", "excerpt": "", "gap": "", "severity": "",
        "nc_id": "", "owner": "", "note": "", "ai": False,
    } for c in kb if c["chapter"] in ("4", "5", "6", "7", "8", "9", "10") and c["text"].strip()]

    d = {"meta": meta, "findings": findings,
         "conclusion": {"result": "", "comment": "", "confirmed": False}}
    save(d)
    print(f"✓ 已初始化 {DATA}：{len(findings)} 条待判条款")
    print(f"  审核编号 {meta['audit_id']}｜组织 {meta['org'] or '（未填）'}｜尺度 {meta['std']}")


def cmd_scope(a):
    d = load()
    if a.mode:
        if a.mode not in MODES or not a.mode:
            sys.exit("审核范围模式非法：full / priority / sample")
        d["meta"]["audit_mode"] = a.mode
    if a.note is not None:
        d["meta"]["audit_mode_note"] = a.note
    save(d)
    mode = d["meta"].get("audit_mode", "")
    docs = len(d["meta"].get("doc_set", []))
    print(f"✓ 审核范围模式：{MODE_CN.get(mode, '未设定')}（{mode or '-'}）｜受审文件 {docs} 份")
    if mode:
        print(f"  口径：{MODE_HINT[mode]}")
    if mode != "full":
        print("  注意：结论只能表述为“受审文件范围内”的符合性结论，不得表述为全套体系文件符合。")


def cmd_add_doc(a):
    d = load()
    if any(x["id"] == a.id for x in d["meta"]["doc_set"]):
        sys.exit(f"文件编号已存在：{a.id}")
    d["meta"]["doc_set"].append({"id": a.id, "name": a.name, "level": a.level, "version": a.version})
    save(d)
    print(f"✓ 登记受审文件：{a.id} {a.name}（{a.level}，{a.version}）")


def cmd_set(a):
    d = load()
    f = find_f(d, a.clause)
    if f is None:
        kb = {c["no"]: c for c in load_kb()}
        if a.clause not in kb:
            sys.exit(f"条款不存在：{a.clause}。请用 clause_lookup.py --verify 核对条款号。")
        f = {"clause": a.clause, "title": kb[a.clause]["title"], "status": "",
             "doc_ref": "", "excerpt": "", "gap": "", "severity": "",
             "nc_id": "", "owner": "", "note": "", "ai": False}
        d["findings"].append(f)

    if a.status is not None:
        if a.status not in STATUSES:
            sys.exit(f"状态非法：{a.status}，可选：符合/部分符合/不符合/未覆盖/不适用")
        f["status"] = a.status
    for k in ("doc_ref", "excerpt", "gap", "severity", "owner", "note"):
        v = getattr(a, k)
        if v is not None:
            if k == "severity" and v not in SEV:
                sys.exit(f"级别非法：{v}，可选：major/minor/observation")
            f[k] = v
    if a.ai:
        f["ai"] = True
    if a.no_ai:
        f["ai"] = False

    if f["status"] in ("部分符合", "不符合", "未覆盖") and f["severity"] in ("major", "minor") and not f["nc_id"]:
        f["nc_id"] = next_nc(d)
    if f["status"] == "符合":
        f["severity"] = ""
        f["nc_id"] = ""
    save(d)
    print(f"✓ {f['clause']} {f['title']}｜{f['status'] or '待判'}"
          f"{'｜' + f['severity'] if f['severity'] else ''}"
          f"{'｜' + f['nc_id'] if f['nc_id'] else ''}")


def cmd_list(a):
    d = load()
    rows = d["findings"]
    if a.status:
        rows = [r for r in rows if r["status"] == a.status]
    if a.chapter:
        rows = [r for r in rows if r["clause"].split(".")[0] == a.chapter]
    for r in rows:
        flag = "※" if r.get("ai") else " "
        print(f"{flag}{r['clause']:<7}|{r['status'] or '待判':<5}|{r['severity'] or '-':<11}|"
              f"{r['nc_id'] or '-':<6}|{r['doc_ref'][:26] or '-':<28}|{r['gap'][:30]}")
    print(f"共 {len(rows)} 条")


def compute_stats(d):
    fs = d["findings"]
    na = [f for f in fs if f["status"] == "不适用"]
    applicable = len(fs) - len(na)
    judged = len([f for f in fs if f["status"] not in ("", "不适用")])
    conf = {k: len([f for f in fs if f["status"] == k]) for k in ("符合", "部分符合", "不符合", "未覆盖")}
    sev = {k: len([f for f in fs if f["severity"] == k]) for k in ("major", "minor", "observation")}
    nc = conf["不符合"] + conf["部分符合"] + conf["未覆盖"]
    return {
        "applicable": applicable, "judged": judged, "coverage": judged / applicable * 100 if applicable else 0,
        "conform_rate": conf["符合"] / applicable * 100 if applicable else 0,
        "counts": conf, "severity": sev, "nc_total": nc, "na": len(na),
        "risk": sev["major"] * 10 + sev["minor"] * 3 + sev["observation"] * 1,
    }


def recommend(s):
    if s["severity"]["major"] > 0 or s["nc_total"] > 15:
        return "不通过"
    if s["nc_total"] > 5:
        return "有条件通过"
    return "通过"


def cmd_stats(a):
    d = load()
    s = compute_stats(d)
    print(f"适用条款 {s['applicable']}｜已判 {s['judged']}｜覆盖率 {s['coverage']:.1f}%｜符合率 {s['conform_rate']:.1f}%")
    print(f"符合 {s['counts']['符合']}｜部分符合 {s['counts']['部分符合']}｜不符合 {s['counts']['不符合']}｜未覆盖 {s['counts']['未覆盖']}｜不适用 {s['na']}")
    print(f"严重 {s['severity']['major']}｜一般 {s['severity']['minor']}｜观察 {s['severity']['observation']}｜加权风险分 {s['risk']}")
    print(f"建议结论：{recommend(s)}（按 nc-grading.md 阈值，须审核员确认）")
    docs = len(d["meta"].get("doc_set", []))
    mode = d["meta"].get("audit_mode", "")
    if docs >= 5 and not mode:
        print(f"⚠ 受审文件 {docs} 份，尚未设定审核范围模式：请先执行 scope --mode full|priority|sample，"
              f"避免全量审核长时间无交付。")


def cmd_conclusion(a):
    d = load()
    if a.result:
        if a.result not in ("通过", "有条件通过", "不通过"):
            sys.exit("结论只能是：通过 / 有条件通过 / 不通过")
        d["conclusion"]["result"] = a.result
    elif a.auto:
        d["conclusion"]["result"] = recommend(compute_stats(d))
    if a.comment is not None:
        d["conclusion"]["comment"] = a.comment
    if a.confirm:
        d["conclusion"]["confirmed"] = True
    save(d)
    print(f"✓ 结论：{d['conclusion']['result'] or '未填'}｜已确认：{d['conclusion']['confirmed']}")


CSV_FIELDS = ["条款", "条款标题", "判定状态", "建议级别", "证据摘录", "缺口说明", "责任部门", "备注"]


def cmd_import(a):
    d = load()
    with open(a.csv, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            no = (row.get("条款") or "").strip()
            if not no:
                continue
            fnd = find_f(d, no)
            if not fnd:
                continue
            st = (row.get("判定状态") or "").strip()
            if st:
                fnd["status"] = st
            m = {"建议级别": "severity", "证据摘录": "excerpt", "缺口说明": "gap",
                 "责任部门": "owner", "备注": "note"}
            for col, key in m.items():
                v = (row.get(col) or "").strip()
                if v:
                    fnd[key] = v
            if fnd["status"] in ("部分符合", "不符合", "未覆盖") and fnd["severity"] in ("major", "minor") and not fnd["nc_id"]:
                fnd["nc_id"] = next_nc(d)
    save(d)
    print(f"✓ 已从 {a.csv} 导入")


def cmd_export(a):
    d = load()
    with open(a.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        w.writeheader()
        for x in d["findings"]:
            w.writerow({"条款": x["clause"], "条款标题": x["title"], "判定状态": x["status"],
                        "建议级别": x["severity"], "证据摘录": x["excerpt"],
                        "缺口说明": x["gap"], "责任部门": x["owner"], "备注": x["note"]})
    print(f"✓ 已导出 {a.out}")


def main():
    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument("--data", default="assets/audit_data.json", help="数据文件路径")

    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", parents=[parent])
    p.add_argument("--audit-id"); p.add_argument("--org"); p.add_argument("--scope")
    p.add_argument("--auditor"); p.add_argument("--reviewer")
    p.add_argument("--std", default="GB/T 19001—XXXX/ISO 9001:2026（征求意见稿）")
    p.add_argument("--date", default=str(date.today()))
    p.add_argument("--mode", default="", help="审核范围模式：full / priority / sample")
    p.add_argument("--mode-note", dest="mode_note", default="", help="范围说明或抽样口径")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("scope", parents=[parent])
    p.add_argument("--mode", choices=["full", "priority", "sample"])
    p.add_argument("--note", help="范围说明：纳入文件、抽样口径、未覆盖文件及后续批次")
    p.set_defaults(func=cmd_scope)

    p = sub.add_parser("add-doc", parents=[parent])
    p.add_argument("--id", required=True); p.add_argument("--name", required=True)
    p.add_argument("--level", default=""); p.add_argument("--version", default="")
    p.set_defaults(func=cmd_add_doc)

    p = sub.add_parser("set", parents=[parent])
    p.add_argument("--clause", required=True)
    p.add_argument("--status"); p.add_argument("--doc-ref", dest="doc_ref")
    p.add_argument("--excerpt"); p.add_argument("--gap")
    p.add_argument("--severity"); p.add_argument("--owner"); p.add_argument("--note")
    p.add_argument("--ai", action="store_true"); p.add_argument("--no-ai", action="store_true")
    p.set_defaults(func=cmd_set)

    p = sub.add_parser("list", parents=[parent])
    p.add_argument("--status"); p.add_argument("--chapter")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("stats", parents=[parent]); p.set_defaults(func=cmd_stats)

    p = sub.add_parser("conclusion", parents=[parent])
    p.add_argument("--result"); p.add_argument("--comment")
    p.add_argument("--auto", action="store_true"); p.add_argument("--confirm", action="store_true")
    p.set_defaults(func=cmd_conclusion)

    p = sub.add_parser("import-csv", parents=[parent])
    p.add_argument("--csv", required=True); p.set_defaults(func=cmd_import)

    p = sub.add_parser("export-csv", parents=[parent])
    p.add_argument("--out", default="assets/audit_findings.csv")
    p.set_defaults(func=cmd_export)

    a = ap.parse_args()
    global DATA
    DATA = Path(a.data)
    a.func(a)


if __name__ == "__main__":
    main()

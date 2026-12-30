#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
generate_word_report.py —— 生成 Word 版文件审核报告

用法：
  python scripts/generate_word_report.py --data assets/audit_data.json --out 文件审核报告.docx
"""

import argparse
import json
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

CHAPTER_TITLES = {"4": "组织环境", "5": "领导作用", "6": "策划", "7": "支持",
                  "8": "运行", "9": "绩效评价", "10": "改进"}
SEV_CN = {"major": "严重不符合", "minor": "一般不符合", "observation": "观察项"}
STATUS_CN = {"": "待判", "符合": "符合", "部分符合": "部分符合", "不符合": "不符合",
             "未覆盖": "未覆盖", "不适用": "不适用"}
MODE_CN = {"full": "全量审核（全部受审文件）", "priority": "重点文件审核（手册+核心程序）",
           "sample": "抽样审核（指定文件/过程）", "": "未设定"}
PRI_CN = {"P1": "P1 立即整改", "P2": "P2 限期整改", "P3": "P3 持续改进"}
IMP_DUE = {"major": "2 周内", "minor": "1 个月内", "observation": "下一版文件发布前"}

KIT = [("质量手册", "质量手册"), ("文件与记录控制程序", "文件控制|记录控制|成文信息"),
       ("风险管理程序", "风险|机遇"), ("人力资源/能力管理程序", "人力资源|能力|培训"),
       ("采购与外部供方控制程序", "采购|供方|供应商"), ("设计与开发控制程序", "设计|开发"),
       ("生产和服务提供控制程序", "生产|服务提供|过程控制"), ("标识与可追溯性规定", "标识|追溯"),
       ("监视和测量资源控制程序", "测量|校准|计量"), ("检验与放行程序", "检验|放行"),
       ("不合格品控制程序", "不合格"), ("纠正措施程序", "纠正措施"),
       ("内部审核程序", "内部审核|内审"), ("管理评审程序", "管理评审"),
       ("持续改进程序", "持续改进|改进")]


def set_font(doc):
    st = doc.styles["Normal"]
    st.font.name = "宋体"
    st.font.size = Pt(12)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    for i in range(1, 4):
        h = doc.styles[f"Heading {i}"]
        h.font.name = "黑体"
        h.element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        h.font.color.rgb = RGBColor(0x0F, 0x4C, 0x81)


def shade(cell, color="1F4E79"):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), color)
    tcPr.append(shd)


def cell_text(cell, text, bold=False, size=9, color=None, align=None):
    cell.text = ""
    p = cell.paragraphs[0]
    if align:
        p.alignment = align
    r = p.add_run(str(text))
    r.font.size = Pt(size)
    r.font.name = "宋体"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    r.bold = bold
    if color:
        r.font.color.rgb = color


def add_table(doc, headers, rows, widths=None, header_fill="1F4E79", size=9, zebra=True):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    t._tbl.tblPr.append(layout)
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        cell_text(c, h, bold=True, size=size, color=RGBColor(0xFF, 0xFF, 0xFF))
        shade(c, header_fill)
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cell_text(cells[i], v, size=size)
            if zebra and ri % 2 == 1:
                shade(cells[i], "F2F5F8")
    if widths:
        for i, w in enumerate(widths):
            t.columns[i].width = Cm(w)
            for row in t.rows:
                row.cells[i].width = Cm(w)
            grid = t._tbl.tblGrid.gridCol_lst[i]
            grid.set(qn("w:w"), str(int(Cm(w).twips)))
    return t


def compute(fs):
    na = sum(1 for f in fs if f["status"] == "不适用")
    applicable = len(fs) - na
    judged = sum(1 for f in fs if f["status"] and f["status"] != "不适用")
    c = {k: sum(1 for f in fs if f["status"] == k) for k in
         ("符合", "部分符合", "不符合", "未覆盖")}
    s = {k: sum(1 for f in fs if f["severity"] == k) for k in ("major", "minor", "observation")}
    return {
        "na": na, "applicable": applicable, "judged": judged,
        "cov": judged / applicable * 100 if applicable else 0,
        "conf": c["符合"] / applicable * 100 if applicable else 0,
        "c": c, "s": s,
        "nc_total": c["不符合"] + c["部分符合"] + c["未覆盖"],
        "risk": s["major"] * 10 + s["minor"] * 3 + s["observation"] * 1,
    }


def recommend(st):
    if st["s"]["major"] > 0 or st["nc_total"] > 15:
        return "不通过"
    if st["nc_total"] > 5:
        return "有条件通过"
    return "通过"


def build_improvements(data, fs):
    """未提供 improvements 时，按不符合项自动生成分级改进建议。"""
    if isinstance(data.get("improvements"), list) and data["improvements"]:
        return data["improvements"]
    ncs = [f for f in fs if f["status"] in ("不符合", "部分符合", "未覆盖")]
    out = []
    for i, f in enumerate(ncs, 1):
        sev = f.get("severity", "")
        note = (f.get("note") or "").strip()
        out.append({
            "id": f"IMP-{i:02d}",
            "priority": "P1" if sev == "major" else ("P3" if sev == "observation" else "P2"),
            "clause": f["clause"],
            "action": note or ("按缺口说明修订文件：" + (f.get("gap") or "").strip()),
            "owner": f.get("owner", ""),
            "due": IMP_DUE.get(sev, "1 个月内"),
            "acceptance": f"修订后文件经审核员复核，{f['clause']} 判定改为“符合”",
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="assets/audit_data.json")
    ap.add_argument("--out", default="文件审核报告.docx")
    args = ap.parse_args()

    data = json.loads(Path(args.data).read_text(encoding="utf-8"))
    meta, fs = data["meta"], data["findings"]
    fs.sort(key=lambda f: [int(p) if p.isdigit() else p for p in f["clause"].split(".")])
    st = compute(fs)
    result = data.get("conclusion", {}).get("result") or recommend(st)
    comment = data.get("conclusion", {}).get("comment") or ""

    doc = Document()
    set_font(doc)
    for sec in doc.sections:
        sec.top_margin = Cm(2.54); sec.bottom_margin = Cm(2.54)
        sec.left_margin = Cm(2.5); sec.right_margin = Cm(2.5)

    # 封面
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(120)
    r = p.add_run("质量管理体系文件审核报告"); r.font.size = Pt(26); r.bold = True
    r.font.name = "黑体"; r._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")

    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("（文件符合性审核）"); r.font.size = Pt(14)
    r.font.color.rgb = RGBColor(0x5B, 0x64, 0x70)

    info = [("受审组织", meta.get("org", "")), ("审核编号", meta.get("audit_id", "")),
            ("审核类型", "文件审核"), ("审核依据", meta.get("std", "")),
            ("审核员", meta.get("auditor", "")), ("审核组长", meta.get("reviewer", "")),
            ("审核日期", meta.get("date", ""))]
    t = doc.add_table(rows=0, cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for k, v in info:
        cells = t.add_row().cells
        cell_text(cells[0], k, bold=True, size=10.5, align=WD_ALIGN_PARAGRAPH.RIGHT)
        cell_text(cells[1], v, size=10.5)
        cells[0].width = Cm(4); cells[1].width = Cm(9)

    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(60)
    r = p.add_run("本报告为文件审核结论，不构成体系运行有效性结论，不能替代现场审核。")
    r.font.size = Pt(9); r.font.color.rgb = RGBColor(0xB3, 0x26, 0x1E)

    doc.add_page_break()

    # 一、审核概况
    doc.add_heading("一、审核概况", level=1)
    docs = meta.get("doc_set", [])
    mode = meta.get("audit_mode", "")
    add_table(doc, ["项目", "内容"], [
        ["受审组织", meta.get("org", "")],
        ["审核编号", meta.get("audit_id", "")],
        ["体系范围", meta.get("scope", "")],
        ["审核依据", meta.get("std", "")],
        ["审核范围模式", MODE_CN.get(mode, MODE_CN[""])],
        ["范围说明", meta.get("audit_mode_note", "") or "—"],
        ["审核方法", "文件审核：逐条款对照标准要求，核查体系文件的覆盖性、充分性与一致性；不判定执行情况。"],
        ["审核员 / 组长", f"{meta.get('auditor', '')} / {meta.get('reviewer', '')}"],
        ["审核日期", meta.get("date", "")],
    ], widths=[3.5, 12.5], size=10)
    if mode and mode != "full":
        p = doc.add_paragraph(
            "范围声明：本次为"
            + ("重点文件审核" if mode == "priority" else "抽样审核")
            + f"，仅对受审的 {len(docs)} 份文件出具符合性结论，未覆盖文件见范围说明；"
              "该结论不得表述为全套质量管理体系文件符合。")
        p.runs[0].font.size = Pt(9)

    # 二、受审文件清单
    doc.add_heading("二、受审文件清单", level=1)
    docs = meta.get("doc_set", [])
    if docs:
        add_table(doc, ["文件编号", "文件名称", "层级", "版本"],
                  [[d.get("id", ""), d.get("name", ""), d.get("level", ""), d.get("version", "")] for d in docs],
                  widths=[3.0, 9.6, 1.8, 1.6], size=9)
    else:
        doc.add_paragraph("（未登记受审文件）")

    # 三、统计
    doc.add_heading("三、审核结果统计", level=1)
    add_table(doc, ["指标", "数值", "说明"], [
        ["适用条款数", st["applicable"], "扣除“不适用”条款"],
        ["已判定条款数", st["judged"], ""],
        ["覆盖率", f"{st['cov']:.1f}%", "低于 95% 表示审核不完整"],
        ["符合率", f"{st['conf']:.1f}%", "符合条款 ÷ 适用条款"],
        ["不符合项总数", st["nc_total"], "不符合 + 部分符合 + 未覆盖"],
        ["严重 / 一般 / 观察", f"{st['s']['major']} / {st['s']['minor']} / {st['s']['observation']}", ""],
        ["加权风险分", st["risk"], "严重×10 + 一般×3 + 观察×1"],
        ["文件符合性结论", result, "须审核员确认后生效"],
    ], widths=[3.6, 4.2, 8.2], size=9)

    doc.add_paragraph()
    counts = []
    for ch, title in CHAPTER_TITLES.items():
        rows = [f for f in fs if f["clause"].split(".")[0] == ch]
        if not rows:
            continue
        counts.append([f"{ch} {title}", len(rows),
                       sum(1 for f in rows if f["status"] == "符合"),
                       sum(1 for f in rows if f["status"] == "部分符合"),
                       sum(1 for f in rows if f["status"] == "不符合"),
                       sum(1 for f in rows if f["status"] == "未覆盖"),
                       sum(1 for f in rows if not f["status"])])
    add_table(doc, ["章节", "条款数", "符合", "部分符合", "不符合", "未覆盖", "待判"],
              counts, widths=[4.2, 2.0, 2.0, 2.0, 2.0, 2.0, 1.8], size=9)
    p = doc.add_paragraph("表 1　按章节分布"); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.runs[0].font.size = Pt(9)

    # 四、不符合项清单
    doc.add_heading("四、不符合项清单", level=1)
    ncs = [f for f in fs if f["status"] in ("不符合", "部分符合", "未覆盖")]
    if ncs:
        rows = []
        for i, f in enumerate(ncs, 1):
            desc = (f.get("gap") or f.get("excerpt") or "").replace("\n", " ")
            rows.append([f.get("nc_id") or f"NC-{i:02d}", f["clause"], SEV_CN.get(f.get("severity"), "—"),
                         desc[:260] + ("※" if f.get("ai") else ""),
                         f.get("doc_ref", ""), f.get("owner", "")])
        add_table(doc, ["编号", "条款", "级别", "事实与缺口", "文件位置", "责任部门"],
                  rows, widths=[1.6, 1.2, 2.0, 6.8, 2.4, 2.0], size=9)
        p = doc.add_paragraph("注：标注“※”的条目为 AI 初判，须审核员复核。")
        p.runs[0].font.size = Pt(9)
    else:
        doc.add_paragraph("本次文件审核未发现不符合项。")

    # 五、文件齐套性
    doc.add_heading("五、文件齐套性", level=1)
    import re
    kit_rows = []
    for label, pat in KIT:
        hit = next((d for d in docs if re.search(pat, d.get("name", "") + " " + d.get("id", ""))), None)
        kit_rows.append([label, "已有" if hit else "缺失/未见",
                         f"{hit['id']} {hit['name']}" if hit else "—"])
    add_table(doc, ["应有文件", "状态", "对应受审文件"], kit_rows, widths=[7.0, 3.0, 6.0], size=9)

    # 六、结论与建议
    doc.add_heading("六、结论与建议", level=1)
    doc.add_paragraph(f"文件符合性结论：【{result}】")
    if mode and mode != "full":
        doc.add_paragraph("（本结论仅适用于受审文件范围，不代表全套体系文件符合。）")
    if comment:
        doc.add_paragraph(comment)
    else:
        doc.add_paragraph("结论说明（由审核员补充）：")

    imps = build_improvements(data, fs)
    cnt = {k: sum(1 for x in imps if x["priority"] == k) for k in ("P1", "P2", "P3")}
    doc.add_paragraph(
        f"改进建议共 {len(imps)} 项：P1 立即整改 {cnt['P1']} 项、P2 限期整改 {cnt['P2']} 项、"
        f"P3 持续改进 {cnt['P3']} 项，逐项措施与验收标志见第七章。")
    doc.add_paragraph("主要风险与整改优先级：")
    for f in sorted(ncs, key=lambda x: {"major": 0, "minor": 1, "observation": 2}.get(x.get("severity"), 3))[:5]:
        doc.add_paragraph(
            f"· {f['clause']} {f['title']}：{f.get('gap') or '文件规定不充分'}（{SEV_CN.get(f.get('severity'), '待定级')}）",
            style="List Bullet")
    doc.add_paragraph("说明：以上结论基于受审文件本身，不代表体系运行有效性；建议对未覆盖条款补充文件，对部分符合条款修订要素后复核。")

    # 七、改进建议清单
    doc.add_heading("七、改进建议清单", level=1)
    if imps:
        rows = [[PRI_CN.get(x.get("priority"), x.get("priority", "")), x.get("clause", ""),
                 (x.get("action") or "").replace("\n", " "), x.get("owner", ""),
                 x.get("due", ""), (x.get("acceptance") or "").replace("\n", " ")] for x in imps]
        add_table(doc, ["优先级", "条款", "建议措施", "责任部门", "建议完成", "验收标志"],
                  rows, widths=[2.6, 1.2, 5.0, 2.2, 2.2, 2.8], size=9)
        p = doc.add_paragraph("注：建议措施由不符合项缺口与审核备注生成，属改进方向建议；P1 建议在 2 周内完成并优先复核。")
        p.runs[0].font.size = Pt(9)
    else:
        doc.add_paragraph("本次审核未发现不符合项，无需专项整改建议；可按体系持续改进机制安排优化。")

    # 附录A
    doc.add_page_break()
    doc.add_heading("附录 A　条款符合性明细表", level=1)
    rows = []
    for f in fs:
        rows.append([f["clause"], f["title"], STATUS_CN.get(f["status"], "待判"),
                     SEV_CN.get(f.get("severity"), "—"), f.get("doc_ref", "") or "—",
                     (f.get("gap") or "")[:60] + ("※" if f.get("ai") else "")])
    add_table(doc, ["条款", "标题", "状态", "级别", "文件位置", "缺口说明"],
              rows, widths=[1.6, 4.2, 1.8, 2.0, 3.2, 3.2], size=8)

    # 页脚
    sec = doc.sections[0]
    p = sec.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("本报告为文件审核结论，不构成体系有效性结论｜依据版本：" +
                  meta.get("std", "GB/T 19001—XXXX/ISO 9001:2026（征求意见稿）"))
    r.font.size = Pt(8); r.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)

    doc.save(args.out)
    print(f"✓ 已生成 {args.out}（{len(fs)} 条条款，不符合 {len(ncs)} 项，结论：{result}）")


if __name__ == "__main__":
    main()

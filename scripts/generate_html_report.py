#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
generate_html_report.py —— 生成单文件离线可编辑 HTML 审核报告

用法：
  python scripts/generate_html_report.py --data assets/audit_data.json --out 审核报告.html
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
TEMPLATE = SKILL / "templates" / "report.html"


def sort_key(f):
    parts = f["clause"].split(".")
    return [int(p) if p.isdigit() else p for p in parts]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="assets/audit_data.json")
    ap.add_argument("--out", default="质量管理体系文件审核报告.html")
    ap.add_argument("--template", default=str(TEMPLATE))
    args = ap.parse_args()

    data = json.loads(Path(args.data).read_text(encoding="utf-8"))
    data["findings"] = sorted(data["findings"], key=sort_key)
    data.setdefault("meta", {})["_builtAt"] = datetime.now().isoformat(timespec="seconds")
    data["meta"]["_savedAt"] = data["meta"].get("_savedAt") or datetime.now().strftime("%Y-%m-%d %H:%M")

    payload = json.dumps(data, ensure_ascii=False, indent=1).replace("</script>", "<\\/script>")
    html = Path(args.template).read_text(encoding="utf-8").replace("__DATA_JSON__", payload)
    Path(args.out).write_text(html, encoding="utf-8")

    fs = data["findings"]
    print(f"✓ 已生成 {args.out}（{len(fs)} 条条款，{Path(args.out).stat().st_size/1024:.0f} KB）")
    print("  打开后可直接修改判定与结论，点“保存当前版本”回写为新的 HTML 文件。")


if __name__ == "__main__":
    main()

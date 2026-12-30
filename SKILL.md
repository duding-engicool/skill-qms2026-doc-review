---
name: ISO9001-2026文件审核技能
slug: iso9001-2026-doc-audit
displayName: ISO9001-2026 文件审核
description: 质量管理体系文件审核工具，依据 GB/T 19001—XXXX（ISO 9001:2026）征求意见稿，逐条款对照审核质量手册、程序文件、作业指导书、记录表单的覆盖性、充分性与一致性；多份文件先确认审核范围再分批推进；输出可在线修改、可保存本地回编的 HTML 交互报告、分级改进建议与 Word 审核报告。适用于内审员、体系工程师做文件符合性审核、换版差距分析和迎审自查
version: 1.1.0
category: quality
author: org-jaxjwo0r
---

# ISO 9001:2026 质量管理体系文件审核

## 任务目标

- 本技能用于：对照 GB/T 19001（ISO 9001:2026）逐条款审核企业质量管理体系**文件本身**——写没写、写得够不够、前后一不一致。
- 能力包含：条款原文检索、受审文件解析、条款覆盖矩阵、五态判定、不符合项分级、文件一致性核查、HTML 交互报告与 Word 报告生成。
- 触发条件：用户提出“审核体系文件”“文件符合性审核”“对照 2026 版查文件”“换版差距分析”“内审前的文件审核”“迎审自查”等。
- 不适用范围：现场审核、执行情况核查、认证审核结论。本技能只出**文件符合性结论**。

## 铁律（最高优先级，违反即判定无效）

1. **条款原文只能取自内置原文**。引用任何条款前，先执行
   `python scripts/clause_lookup.py --clause <条款号>`，禁止凭记忆复述、改写或推断条款内容。

2. **条款号必须先过存在性校验**。脚本返回“条款号校验未通过”时，**不得继续判定**，
   须向用户核实条款号；绝不自行编造该条款要求。

3. **不得混用版本与体系**。本技能知识库只含 GB/T 19001—XXXX（ISO 9001:2026）征求意见稿；
   2015 版条款、IATF 16949 补充条款（如 8.5.1.1 控制计划）不得作为本技能判定依据。
   涉及 2015 版旧编号时，只能作为“可能是旧版残留”的线索提示。

4. **文件审核不判执行**。只能判“文件有没有规定、规定是否充分、文件间是否一致”；
   不得写“未执行”“记录造假”“体系失效”一类结论。需要现场证据的问题，列入“建议现场核实”清单。

5. **每条判定必须五要素齐全**：条款号 + 标准原文摘录/要点 + 文件位置 + 文件原文摘录 + 结论。
   缺任何一项，该条只能标“待核实”，不得给结论。

6. **分级只是建议**。major/minor/observation 依 `references/nc-grading.md` 给出，最终定级与结论由审核员确认；
   报告中所有 AI 初判条目必须带“※”标记。

7. **不确定就交还用户**。条款适用性有争议（如设计开发是否删减）、文件表述含糊、多份文件规定冲突时，
   输出双方依据并请用户确认，不代替审核员做专业判断。

8. **版本状态必须随报告披露**。当前知识库为征求意见稿，报告页脚、结论页均须保留版本提示；
   正式版发布后必须重新构建知识库并复核全部判定。

9. **多份文件先定范围，不得闷头开审**。受审文件达到 5 份及以上，或用户一次给出整套四级文件、
   只有目录/压缩包时，必须先执行第 0 步的范围闸门，用户确认后再动手；未确认就逐份审核属违规。

## 前置准备

- 依赖：Python 3.9+，`pymupdf`（解析 PDF）、`python-docx`（解析/生成 Word）、`jinja2` 非必需。
- 知识库：`references/clauses.json`（162 条条款，含页码与原文）、`references/01-标准原文/`（按章拆分，可逐字引用）。
- 数据文件：`assets/audit_data.json`（审核记录，唯一数据源）、`assets/doc_index.json`（受审文件索引）。
- 自检：`python scripts/clause_lookup.py --verify` 应输出“自检结果：通过”。

## 操作步骤

### 0. 审核范围闸门（强制，先于立项）

**触发条件**（满足任一即触发）：

- 用户一次提供或指向 **5 份及以上**体系文件；
- 提供的是整套体系（手册 + 程序 + 作业指导书 + 表单）或仅有文件目录、压缩包；
- 用户要求“全套审一遍”“把所有文件都过一遍”，但未说明期限。

**动作**：动手解析前，必须用 `interaction_ask` 让用户三选一，并在选项中写明时间代价：

1. **全量审核**：全部文件 × 4—10 章，分批推进（每批约 8—10 份），逐批出阶段报告；耗时最长。
2. **重点文件审核**：手册 + 6—8 份核心程序（条款覆盖最集中的文件），其余列入后续批次；通常 1 批完成。
3. **抽样审核**：用户指定文件或按过程抽样（如只审 C3 采购外包相关文件）；最快，但结论只覆盖抽样范围。

同时确认：**是否需要分批交付阶段报告**、**期望完成时间**。用户不选就不进入解析与判定。

**落地记录**（立项时写入，报告自动披露）：

```bash
python scripts/audit_record.py init --audit-id FA-2026-001 --org "某某机械" \
  --scope "精密机加工；生产部、质量部；单厂区" \
  --mode priority --mode-note "本次审手册+8 个核心程序；其余 9 个程序与作业文件列入第二批"

# 立项后调整范围（含追加文件后的重设）
python scripts/audit_record.py scope --mode full \
  --note "分三批：手册+COP；SP/MP 程序；作业文件与表单"
```

模式取值：`full` / `priority` / `sample`。可用 `audit_record.py scope --mode … --note …` 随时调整，
`stats` 在文件 ≥5 份但未设模式时会告警。

**结论表述约束**：`priority` / `sample` 模式下，结论只能写“受审文件范围内符合”，
不得写“体系文件全部符合”；报告首页与 Word 概况页会自动加范围声明，页脚保留未覆盖文件说明。

**分批推进规则**：同一审核项目内，`audit_data.json` 持续累加，不必每批重新 init；
每批结束先出阶段报告（HTML/Word），最后一批再定稿结论。批次划分建议按文件层级
（手册 → COP 程序 → SP/MP 程序 → 作业文件 → 表单），不要按条款章节切，避免同一文件反复打开。

### 0.1 立项与文件登记

```bash
python scripts/audit_record.py init --audit-id FA-2026-001 --org "某某机械制造有限公司" \
  --scope "精密机加工产品；生产部、质量部、技术部；单厂区" --auditor "张工" --reviewer "李工"

python scripts/audit_record.py add-doc --id QM-001 --name 质量手册 --level 一级 --version A/0
python scripts/audit_record.py add-doc --id QP-01 --name 文件控制程序 --level 二级 --version A/0
```

`init` 会把 4–10 章全部有正文的条款预填为“待判”。缺哪类文件就记哪类“未覆盖”，不要跳过。

### 1. 解析受审文件

```bash
python scripts/ingest_docs.py --dir ./受审文件 --out assets/doc_index.json
```

支持 docx/pdf；输出每份文件的章节、页码、条款号线索。扫描件请先 OCR，否则解析为空。

### 2. 生成覆盖矩阵

```bash
python scripts/coverage_matrix.py --docs assets/doc_index.json --out-prefix assets/coverage
```

产出 `assets/coverage.csv`（工作底稿）与 `assets/coverage.md`（按章统计）。
脚本给的是**文本相似度候选**，不是结论；低于高置信阈值（默认 0.35）的条款会在 md 中单列，优先人工核查。

### 3. 逐条判定（核心步骤）

对每条条款按以下顺序操作：

1. 取要求与检查点：`python scripts/clause_lookup.py --requirements 7.1.5.2`
   —— 输出该条所有“应”句，直接作为核对清单。
2. 打开 `doc_index.json` 对应章节，核对六个充分性要素（职责、时机、方法与准则、输入输出、异常处置、闭环），
   见 `references/audit-criteria.md` 第四节。
3. 写入判定：

```bash
python scripts/audit_record.py set --clause 4.1 --status 部分符合 \
  --doc-ref "QM-001 §4.1" \
  --excerpt "手册4.1仅列出外部因素与内部因素，未提及气候变化" \
  --gap "未按标准要求确定气候变化是否为相关因素" \
  --severity minor --owner 质量部 --ai
```

状态取值：`符合` / `部分符合` / `不符合` / `未覆盖` / `不适用`，判定标尺见 `references/audit-criteria.md` 第三节。
`--ai` 表示该结论为系统初判，报告会打“※”。审核员复核后去掉该标记。

批量场景：把 `coverage.csv` 的判定列填好后 `python scripts/audit_record.py import-csv --csv assets/coverage.csv`。

### 4. 一致性核查

```bash
python scripts/consistency_check.py --docs assets/doc_index.json
```

自动查三类：引用了不存在的文件、术语混用、引用了本版不存在的条款号。
职责冲突、流程矛盾须人工比对，比对清单见 `references/audit-criteria.md` 第五节。

### 5. 统计与结论

```bash
python scripts/audit_record.py stats
python scripts/audit_record.py conclusion --auto          # 按阈值给建议
python scripts/audit_record.py conclusion --result 有条件通过 --comment "…" --confirm
```

结论三档（通过/有条件通过/不通过）阈值见 `references/nc-grading.md` 第六节。
覆盖率低于 95% 时不得下结论，先补判。

### 6. 生成报告

```bash
python scripts/generate_html_report.py --data assets/audit_data.json --out 文件审核报告.html
python scripts/generate_word_report.py --data assets/audit_data.json --out 文件审核报告.docx
```

HTML 报告特性（满足“AI 结论可能不准、要自己改”的需求）：

- 所有判定、级别、证据、缺口、责任部门、结论说明均可直接编辑；
- 修改即时重算覆盖率、符合率、不符合项数、风险分；
- 每次修改自动暂存在浏览器本地，误关不丢；
- 点“保存当前版本（下载 HTML）”，把修改写进新 HTML 文件，**下次打开原样还原**，可继续改；
- 另可导出 JSON / CSV、恢复初始版本、打印（A4 自动分页，隐藏编辑控件）。
- 概要区披露“审核范围模式 + 范围说明”，非全量模式时首页自动挂“结论仅适用于受审文件”标签；
- **第七章“改进建议”**：按不符合项自动生成 P1/P2/P3 分级建议（措施、责任部门、建议完成、验收标志），
  可直接编辑；点“按不符合项重新生成建议”可恢复自动生成口径。

## 脚本索引

| 脚本 | 作用 | 关键参数 |
|---|---|---|
| `scripts/build_kb.py` | 从标准 PDF 重建知识库（正式版发布后重跑） | `--pdf` `--out` `--std-name` `--status` |
| `scripts/clause_lookup.py` | 条款原文检索、存在性校验、应句提取、自检 | `--clause` `--requirements` `--chapter` `--search` `--verify` `--json` |
| `scripts/ingest_docs.py` | 受审文件解析为章节索引 | `--docs` `--dir` `--out` `--level` |
| `scripts/coverage_matrix.py` | 条款—章节候选匹配、按章统计 | `--docs` `--min-score` `--high` `--top` |
| `scripts/audit_record.py` | 审核记录增删改查、统计、结论、范围模式 | `init/scope/add-doc/set/list/stats/conclusion/import-csv/export-csv` |
| `scripts/consistency_check.py` | 引用、术语、条款号一致性核查 | `--docs` `--json` |
| `scripts/generate_html_report.py` | 生成离线可编辑 HTML 报告 | `--data` `--out` |
| `scripts/generate_word_report.py` | 生成 Word 审核报告 | `--data` `--out` |

## 参考索引

| 文件 | 内容 | 何时读 |
|---|---|---|
| `references/01-标准原文/` | 按章拆分的标准原文，带页码溯源 | 需要阅读成段原文、上下文时 |
| `references/clauses.json` | 162 条条款结构化索引 | 脚本自动读取，不手工编辑 |
| `references/audit-criteria.md` | 审核准则：边界、五态标尺、充分性六要素、一致性清单 | 判定拿不准时 |
| `references/nc-grading.md` | 严重/一般/观察项定义、典型情形、统计口径、结论阈值 | 定级与写结论时 |
| `references/doc-structure-map.md` | 条款→文件类型映射、2026 版结构变化提示、齐套性清单 | 定位文件、判断缺什么文件时 |
| `references/report-spec.md` | 数据模型、两类报告结构、编辑保存机制 | 改报告或二次开发时 |

## 交付物形态

1. `文件审核报告.html`：单文件离线，可编辑、可回编保存，适合内审会议投屏与逐条修订；含审核范围声明与分级改进建议。
2. `文件审核报告.docx`：正式归档版，含封面、概况（含范围模式）、统计、不符合项清单、齐套性、结论与分级改进建议清单、附录全条款明细。
3. `assets/coverage.csv`、`assets/audit_findings.csv`：可进 Excel 继续加工。

## 使用示例

### 示例 1：单份质量手册审核
- 场景：体系换版前，先看手册够不够 2026 版要求。
- 步骤：`init` → `ingest_docs --docs QM-001.docx` → `coverage_matrix` → 逐条 `clause_lookup --requirements` 核对 → `set` → 出 HTML/Word。
- 要点：手册通常只写“原则性要求”，程序层面的细则缺失应记在对应条款的缺口里，不要重复开不符合项。

### 示例 2：全套四级文件审核
- 场景：内审前自查，手册+12 个程序+作业指导书+表单，共 30 余份。
- 步骤：**先范围闸门**（三选一，确认分批与交付时间）→ `init --mode …` → `ingest_docs --dir` 一次解析 → 覆盖矩阵按批 → `consistency_check` → 统计 → 每批阶段报告，末批定稿。
- 要点：先跑一致性核查，能一次性消掉大量“引用了不存在的 WI/QR”类问题；不要按条款章节切批，按文件层级切批。

### 示例 3：审核员修改 AI 结论
- 场景：AI 判“4.1 未覆盖”，审核员认为手册 4.2 已间接覆盖。
- 操作：打开 HTML，把 4.1 状态改为“符合”，补证据与说明，点“保存当前版本”，把新 HTML 归档；再重新生成 Word。
- 要点：改完后用 `export CSV` 回填 `audit_data.json`（或直接在 HTML 定稿后再出 Word），保持两份报告一致。

## 常见错误

| 错误 | 后果 | 正确做法 |
|---|---|---|
| 凭记忆写条款要求 | 条款号或措辞失真，结论不可信 | 先 `clause_lookup.py` 取原文 |
| 把“文件没写”写成“未执行” | 超出文件审核边界 | 写“未覆盖”，另列现场核实建议 |
| 用 2015 版条款号判定 | 张冠李戴（如 8.5.1.1） | 条款号过存在性校验 |
| 只看手册不看程序 | 漏判细则缺失 | 按 `doc-structure-map.md` 定位到最直接承载文件 |
| 覆盖率不足就下结论 | 结论无效 | 覆盖率 ≥95% 才出结论 |
| 直接把 AI 分级当定级 | 定级失真 | 审核员复核，去掉 `--ai` 标记 |

## 变更日志

### v1.1.0（2026-11-30）
- 新增**审核范围闸门**：受审文件 ≥5 份或整套提交时，强制先确认全量/重点/抽样，并写入 `audit_mode`；
  报告首页、Word 概况页与页脚自动披露范围与未覆盖文件，结论限定为“受审文件范围内”
- 新增 `audit_record.py scope` 子命令与 `init --mode/--mode-note`；`stats` 对未设模式的多文件项目告警
- 报告新增**第七章 改进建议**：按不符合项自动生成 P1 立即 / P2 限期 / P3 持续三档建议，含措施、责任部门、建议完成、验收标志；HTML 可编辑回编，Word 输出清单表
- 同步更新 `references/report-spec.md` 数据模型与章节结构

### v1.0.0（2026-11-30）
- 建立知识库：GB/T 19001—XXXX（ISO 9001:2026）征求意见稿，162 条条款，按章拆分并保留页码溯源
- 新增 `build_kb.py`：正式版发布后可一键重建知识库
- 新增 `clause_lookup.py`：条款检索、存在性校验（防编造闸门）、应句提取、自检
- 新增 `ingest_docs.py` / `coverage_matrix.py` / `consistency_check.py` / `audit_record.py`
- 新增 HTML 交互报告：可编辑、自动暂存、可回编保存为本地文件
- 新增 Word 报告：封面、统计、不符合项、齐套性、结论、全条款附录

## 姊妹技能衔接

- **ISO9001质量管理体系文件生成**：本技能审出的缺口，可直接用该技能补写/修订文件；两者共用四级文件编号口径（QM/QP/WI/QR）。
- **内审不符合项判定技能**：本技能只做文件层面判定；进入现场审核后，发现的不符合项录入与验证走该技能，分级口径一致（严重/一般/观察）。
- 分工原则：生成技能管“写”，本技能管“查文件”，判定技能管“现场取证与整改验证”，互不重复。

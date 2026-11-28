---
name: literature-translator
description: >-
  面向科研文献的可复核双语翻译 Skill。用于把一篇真实科研论文（PDF 或已提取文本）
  翻译成目标语言，输出"段落级原文-译文对照 + 术语表 + 核验报告"的结构化结果。
  重点解决文献翻译的四个高频问题：术语稳定（术语表锁定同一译名）、段落完整
  （跨页/跨栏不漏段不重段不错位）、关系准确（指代、否定、限定、因果让步、数字单位、
  公式与文献编号一致）、可核验（每段译文可回到原文并说明译法依据）。
  触发场景：翻译论文/文献、做双语对照、术语表驱动翻译、长文分段续译、译文核验、
  科研阅读中的段落级精读翻译；或在 /input/ 出现 case.json 与 task.md 的文献翻译案例时启用。
---

# literature-translator — 可复核的科研文献双语翻译

把真实科研文献翻译成目标语言，交付"逐段可回到原文证据"的双语对照结果，而不是只给大意或改写。
本 Skill 的定位是**术语表驱动 + 段落级对齐 + 长文分段续译 + 译文核验**的轻量流水线，
允许只聚焦一个明确方向，但要求每一步都能被复核。

## 核心原则（贯穿全程）

1. **先读原文，再翻译**：翻译前必须真正读到原文文本，不依据文件名或领域标签臆测内容。
2. **术语锁定**：术语表一旦建立即全篇锁定，标题、摘要、正文、图注、结论中的同一术语使用同一译名。
3. **段落一一对应**：每个源文段落对应且只对应一个译文段落，段号稳定，跨页/跨栏时拼回完整段落。
4. **关系不得改写**：指代对象、否定、限定条件、因果与让步、数字单位、公式与文献编号必须与原文一致。
5. **可核验、不装懂**：每段译文给出原文定位（页码/段落/节）；译不准、未报告、无法判断、材料冲突都必须显式标注，
   不得把不确定内容写成确定事实。

## 输入约定

- `/input/case.json`：案例定义（含 `case_id` 等字段；字段名可能不同，需先打印键后自适应读取）。
- `/input/task.md`：本题任务说明，可能指定材料路径、目标语言、翻译范围（全文/某节/某段落区间）与输出要求。
- 材料（通常是 PDF）：路径由 `case.json` 或 `environment/resources.yaml` 给出；PDF 只提供真实原文件，
  不提供预抽取的答案层，必须实际解析。
- 若环境存在 `environment/resources.yaml`，先读它：其中 `interface-example`、`execution-contract` 定义了
  本题实际的输入/输出契约。**执行契约优先于本 Skill 的默认输出模式**；没有时使用本 Skill 自带的
  `templates/result_schema.json` 作为默认 schema。
- 工作目录 `/app/work`，最终结果与可编辑产物写入 `/app/output`。

## 工作流

### Phase 0 — 读题与边界确认（1–2 次模型调用）

1. 读取 `/input/case.json` 并打印其键；读取 `/input/task.md` 全文。
2. 确定：`case_id`、材料路径、源语言、目标语言、翻译范围、特殊输出要求。
3. 读取 `environment/resources.yaml`（若存在），据此定位 `interface-example`、`execution-contract` 与材料文件。
4. 若拿到 `execution-contract` / `interface-example`，读出其中的 `output_contract` 字段清单并在后续严格遵循。
5. 把以上"任务边界"写成一个简短记录，供后续阶段引用。

### Phase 1 — 原文提取（尽量零模型调用，脚本完成）

使用 `scripts/translate_pipeline.py extract`（内部优先 `pdftotext -layout`，保留 `\f` 分页标记）提取原文，
或调用环境提供的 `pdf-text-tool`。要求：

- 保留页码（用 `\f` 或 `<PAGE n>` 标记）、段落边界、节标题、图表题注、公式、文献引用标记。
- 双栏 PDF 需按栏序正确展开，避免把左右栏混成一列。
- 文字层缺失、扫描件模糊 → 改用 `ocr-tool`，并在结果中标记 `source_extraction: ocr`。
- 提取后统计页数、段落数、总字数，记录为 `source_profile`。

### Phase 2 — 术语表构建与锁定（1–2 次模型调用）

1. 从标题、摘要、关键词、节标题与正文抽取领域术语。
2. 每个术语确定**唯一**规范译名；同义表达归并到同一译名。建立术语表
   `[{source_term, target_term, first_location, domain, confidence}]`。
3. 术语存疑（多义、无标准译名）→ 仍选定一个规范译名，但标 `confidence: low` 并列入待人工确认清单。
4. 术语表一旦生成即**锁定**：后续任何译文必须复用该译名，禁止就地另译。
5. 术语表写入 `/app/work/glossary.json`（持久化，供脚本强制校验）。

### Phase 3 — 分段（零模型调用，脚本完成）

使用 `scripts/translate_pipeline.py segment`：

- 按段落/节切分，生成稳定段号 `seg_0001, seg_0002, …`。
- 跨页、跨栏的段落拼回为一条完整段落，只在语义边界处切分；不重、不漏、不错位。
- 每条记录 `{segment_id, source_text, source_location: {page, section, paragraph_index}}`。
- 输出 `segments.json`，并打印覆盖率（源段落数 = 分段数）。

### Phase 4 — 逐段翻译（批量，控制调用次数）

按段翻译，每批携带三样上下文：

1. 已锁定的术语表（目标译名必须与之一致）；
2. 当前节标题与上一段的结尾（保证长文续译衔接）；
3. 明确约束：数字、单位、公式符号与 LaTeX、图表编号、文献引用标记 `[n]` / `(Author, year)` 原样保留；
   否定（not/no/without/unless）、限定（only/if/may/suggest）、因果让步（because/although/despite）不得丢失或翻转；
   代词指代在目标语言中保持可解且不与上下文冲突。

每段产出 `{segment_id, target_text, notes}`。若某段译不准，`notes` 写明依据与存疑点，不得含混带过。
预算意识：把整篇按语义批次翻译，避免逐句产生过多模型调用；先完成全部段落，再统一核验。

### Phase 5 — 核验（脚本为主 + 1–2 次模型调用）

1. **术语一致性**：脚本对每段译文对照术语表做子串/词形检查，报告不一致项。
2. **完整性**：脚本检查每个源段是否有且仅有一段译文，报告缺失、重复、错位。
3. **关系准确**：脚本用正则核对数字、单位、公式标记、图表编号、文献引用标记；模型人工复核否定、限定、
   因果让步、指代是否被改写。产出 `needs_human_review` 清单（逐项给定位与原因）。
4. 汇总为 `verification.json`：每类检查的 `checked / passed / flagged` 计数与明细。

### Phase 6 — 输出（脚本组装，可编辑产物落盘）

全部写入 `/app/output/`：

1. `result.json` — 结构见 `templates/result_schema.json`，必须包含 `case_id` 与执行契约要求的所有字段。
2. `translation_bilingual.md` — 段落级原文/译文对照表（段号、页码、源文、译文、依据/存疑），用
   `templates/bilingual.md` 渲染。
3. `glossary.json` — 术语表（含一致性核验结果）。
4. `verification.json` 与 `verification_report.md` — 核验报告与人工确认清单。
5. `source_profile.json` — 提取统计（页数、段落数、字数、提取方式）。

`result.json` 必须诚实反映状态：`success`（完成）/ `partial`（部分完成，说明缺失范围）/ `failed`（失败，说明原因）。
不确定性、材料缺失、无法判断分别单列，不得混入主结果。

## 输出契约（默认；执行契约优先）

见 `templates/result_schema.json`。核心字段：

- `case_id`：来自 `/input/case.json`（必填）。
- `status`、`task_type`、`source_profile`、`translation`（含 `segments` 与 `coverage`）、
  `terminology`（含 `glossary` 与 `consistency_report`）、`verification`、`uncertainty`、`change_log`。
- 每个译段带 `source_location`（页码/节/段号），保证可复核。

## 异常处理（遇到就处理，不要装成功）

| 情形 | 处置 |
|-|-|
| 文字层缺失 / 扫描件模糊 | 转 `ocr-tool`；在 `source_profile` 标 `ocr`，并在结果标 `partial` 与人工确认清单 |
| 双栏排版 | 分栏展开后再分段；拿不准处列入核验清单 |
| 公式、表格为图片 | 保留图片引用与编号，翻译周围文字，标 `flagged`（图像内容需人工确认） |
| 参考文献无法解析 | 保留原始引用标记，不猜测条目内容，标 `flagged` |
| 原文残缺 / 语言混杂 | 明确标注缺失区间与混杂位置，`status: partial` |
| 术语无标准译名 | 选一个规范译名锁定，标 `confidence: low` 并入待确认清单 |
| 任何脚本报错 | 打印真实错误；能退化为手工步骤则手工完成并在 `change_log` 记录，否则如实标 `failed` |

## 资源清单（相对本 Skill 根目录）

- `scripts/translate_pipeline.py`：提取/分段/术语校验/关系校验/组装输出的确定性脚本（stdlib only）。
- `templates/result_schema.json`：默认 `result.json` schema。
- `templates/bilingual.md`：双语对照 Markdown 模板。
- `references/terminology_rules.md`：术语表格式与锁定规则。
- `references/segmentation_rules.md`：跨页/跨栏分段与段号约定。
- `references/verification_checklist.md`：数字/单位/公式/图表/引用/否定/限定的逐项核验口径。
- `examples/minimal_example.md`：最小调用示例（输出内容为示意，非正式案例答案）。

脚本用法见 `README.md`；所有脚本只依赖 Python 标准库，任何环境下 `python3` 即可运行。

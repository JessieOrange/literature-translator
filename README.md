# literature-translator — 可复核的科研文献双语翻译 Skill

面向真实科研论文的翻译 Skill，交付**段落级原文-译文对照 + 术语表 + 核验报告**，
重点改善术语一致性、长文分段完整、关系准确与结果可核验。允许聚焦单一方向，本实现选择
**术语表驱动 + 段落级对齐 + 长文分段续译 + 译文核验**的轻量流水线。

## 目录结构

```
SKILL.md                        # Skill 本体：工作流、输入输出契约、异常处理
README.md                       # 本文档
scripts/translate_pipeline.py   # 确定性脚本（仅标准库）
templates/result_schema.json    # 默认 result.json schema
templates/bilingual.md          # 双语对照 Markdown 模板
references/terminology_rules.md # 术语表格式与锁定规则
references/segmentation_rules.md# 分段与段号约定
references/verification_checklist.md # 核验口径
examples/minimal_example.md     # 最小调用示例（示意输出）
```

## 依赖与运行环境

- 脚本仅依赖 Python 3 标准库；文本提取优先使用系统 `pdftotext`（poppler-utils）。
- 扫描件/无文字层 PDF 需要 `ocr-tool`（评测环境提供）。
- 无任何第三方 Python 包，`python3 scripts/translate_pipeline.py --help` 即可查看用法。

## 输入

- `/input/case.json`：案例定义，含 `case_id` 等（字段名可能不同，先打印键后自适应）。
- `/input/task.md`：任务说明，可能指定材料路径、目标语言与翻译范围。
- 材料 PDF：路径由 case.json 或 `environment/resources.yaml` 给出。
- 若环境有 `execution-contract` / `interface-example`，以其中的 `output_contract` 为准。

## 输出（写入 /app/output/）

| 文件 | 内容 |
|-|-|
| `result.json` | 结构化主结果（case_id + 分段译文 + 术语表 + 核验 + 状态/不确定性/变更记录） |
| `translation_bilingual.md` | 段落级原文/译文对照（段号、页码、依据/存疑） |
| `glossary.json` | 术语表 |
| `verification.json` + `verification_report.md` | 核验结果与人工确认清单 |
| `source_profile.json` | 提取统计（页数/段落数/字数/提取方式） |

## 完整调用步骤（脚本子命令）

```bash
# 1. 提取原文（保留分页标记）
python3 scripts/translate_pipeline.py extract --pdf paper.pdf --out /app/work

# 2. 分段（稳定段号 + 页码定位）
python3 scripts/translate_pipeline.py segment --text /app/work/source_text.txt --out /app/work

# 3. 模型构建术语表 → 写入 /app/work/glossary.json（格式见 references/terminology_rules.md）

# 4. 模型逐段翻译，回填 segments.json 每段的 target_text 与 notes

# 5. 核验
python3 scripts/translate_pipeline.py verify-terms  --segments /app/work/segments.json --glossary /app/work/glossary.json
python3 scripts/translate_pipeline.py verify-cover  --segments /app/work/segments.json
python3 scripts/translate_pipeline.py verify-relations --segments /app/work/segments.json

# 6. 组装输出
python3 scripts/translate_pipeline.py assemble --case-id CASE_ID \
  --segments /app/work/segments.json --glossary /app/work/glossary.json \
  --verification /app/work/verification.json --out /app/output
```

## 关键方法

1. **术语锁定**：术语表先建后锁，脚本机械校验全篇译名一致（术语稳）。
2. **语义分段**：跨页/跨栏拼回完整段落，稳定段号一一对应（段落全）。
3. **约束翻译**：数字/单位/公式/图表编号/引用标记/否定/限定/指代不得改写（关系准）。
4. **逐段定位**：每段译文带页码/节/段号，译不准显式标注（可核验）。

## 适用场景与限制

- 适用：有文字层的科研 PDF 的整篇或段落区间翻译、双语对照、术语表复用、译文核验。
- 限制：不保证文学性润色；扫描件依赖 OCR 质量；公式/表格为图片时只能保留引用并标注人工确认；
  参考文献条目本身不重建。翻译质量上限受所加载模型能力约束。

## 失败处理与自查

- 文字层缺失 → 转 OCR 并标 `source_extraction: ocr`。
- 任何脚本报错 → 打印真实错误，可退化为手工步骤并在 `change_log` 记录，否则如实标 `failed`。
- 自查口径见 `references/verification_checklist.md`；完整性以 `verify-cover` 的 `complete` 字段为准。

# 最小调用示例（示意，非正式案例答案）

> 说明：以下输入输出为**示意**，用于说明接口与完整流程，不冒充任何正式测试案例结果。

## 输入

`/input/case.json`（示意）：

```json
{ "case_id": "demo-001", "material": "/input/paper.pdf", "target_language": "zh", "scope": "abstract" }
```

`/input/task.md`（示意）：翻译摘要为中文，输出双语对照并给出术语表与核验清单。

## 调用方式

```bash
python3 scripts/translate_pipeline.py extract --pdf /input/paper.pdf --out /app/work
python3 scripts/translate_pipeline.py segment --text /app/work/source_text.txt --out /app/work
# 模型：据 segments.json 建术语表 → glossary.json；逐段翻译回填 target_text/notes
python3 scripts/translate_pipeline.py verify-terms  --segments /app/work/segments.json --glossary /app/work/glossary.json
python3 scripts/translate_pipeline.py verify-cover  --segments /app/work/segments.json
python3 scripts/translate_pipeline.py verify-relations --segments /app/work/segments.json
python3 scripts/translate_pipeline.py assemble --case-id demo-001 \
  --segments /app/work/segments.json --glossary /app/work/glossary.json \
  --verification /app/work/verification.json --out /app/output
```

## 示意输出（节选）

`/app/output/result.json`：

```json
{
  "case_id": "demo-001",
  "status": "success",
  "task_type": "literature_translation",
  "translation": {
    "segments": [
      {
        "segment_id": "seg_0001",
        "source_text": "We report the synthesis of a novel catalyst.",
        "target_text": "我们报道了一种新型催化剂的合成。",
        "source_location": { "page": 1, "section": "Abstract", "paragraph_index": 1 },
        "notes": "novel→新型（锁定）"
      }
    ]
  },
  "terminology": {
    "glossary": [
      { "source_term": "catalyst", "target_term": "催化剂", "first_location": "seg_0001", "confidence": "high" }
    ]
  },
  "verification": {
    "relations": { "checked_segments": 1, "flagged_segments": 0, "flags": [] }
  }
}
```

`/app/output/translation_bilingual.md`（节选）：

```markdown
## seg_0001 — 页码 1 / 节 Abstract / 段 1
**原文**
We report the synthesis of a novel catalyst.
**译文**
我们报道了一种新型催化剂的合成。
**依据/存疑**：novel→新型（锁定）
```

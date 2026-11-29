# result.json 结构化输出契约

每个案例最终写入 `/app/output/result.json`。保留输入中的 `case_id` 与 `output_contract` 要求的全部字段，并额外包含下列结构。

## 顶层结构

```json
{
  "case_id": "<来自 /input/case.json>",
  "status": "success | partial | cannot_determine | refused",
  "status_reason": "简短说明（异常时写清原因与可人工接管位置）",
  "source_language": "en",
  "target_language": "zh",
  "source_material": {"path": "...", "pages": 12, "layout": "single|double", "parsed_by": "pdf-text-tool|ocr-tool"},
  "result": { "...": "按 output_contract 的答案/结构化字段" },
  "bilingual": [ "...": "逐段对齐，见下" ],
  "term_table": [ "...": "术语表，见 term_table_template.md" ],
  "segmentation": [ "...": "分段清单，见 segmentation_rules.md" ],
  "self_check_report": [ "...": "自检清单结果" ],
  "uncertainty": [ "...": "不确定与无法判断项" ],
  "changes": [ "...": "回填修正记录" ],
  "evidence": { "...": "页码/段落/图表/字段/公式定位" }
}
```

## 逐段对齐元素（bilingual[] 每项）

```json
{
  "para_id": "P2.1",
  "source_locator": {"page": 3, "section": "2.1", "paragraph": 1, "span": "栏2 行3-9"},
  "cross": "none | cross_page | cross_column | cross_section",
  "source_text": "原文（保留原样）",
  "translation": "译文",
  "confidence": "confirmed | inferred | uncertain | cannot_determine",
  "basis": "译法依据（术语/关系/公式保留说明）",
  "uncertain_items": [{"locator": "句3", "item": "...", "reason": "..."}]
}
```

## output_contract 透传（重要）

若 `/input/case.json` 带 `output_contract`（题目要求的字段名/结构），必须先满足它：
- 把契约要求的字段写入 `/app/work/output_fields.json`（一个 JSON 对象）；
- `assemble_result.py` 会把它原样放进 `result` 字段，不增删不改写；
- `bilingual`、`term_table`、`self_check_report` 等是**附加**证据，不能替代契约字段。

## 量化指标（self_check_report.metrics）

`assemble_result.py` / `verify_translation.py` 产出的 `metrics` 至少包含：

| 字段 | 含义 |
|------|------|
| `term_consistency_rate` | 术语一致率（含分区与漂移检查后） |
| `paragraph_completeness_rate` | 段落完整率（按段 ID 统计已译比例） |
| `number_preservation_rate` | 数字保持率 |
| `citation_preservation_rate` | 文献编号保持率 |
| `relation_score` | 否定/限定/因果关系的保持得分 |
| `quality_score` | 上述加权综合分（0–100） |

这些指标用于自查与"相对基础 Agent 的增量"说明，**不得**当作平台最终评分。

## 状态判定（status）
- `success`：全文（或任务指定区间）翻译完成，自检通过或仅有已标注的小项。
- `partial`：完成一部分，明确写出完成边界与未完成原因。
- `cannot_determine`：材料无法判断（如原文不可辨、材料冲突），不把推测写成事实。
- `refused`：超出能力或权限，说明原因与可人工接管位置。

## 诚实要求
- `uncertainty` 与 `uncertain_items` 必须列出所有未定/无法判断处，不得留空后再在正文里含混处理。
- 无法判断的事实不得写入 `result` 作为确定结论。
- 部分完成必须标注边界，禁止把缺失补成"看起来完整"。

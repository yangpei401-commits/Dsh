# 端到端运行示例（演示数据）

> 本示例使用**自造的两段英文材料**（`demo/input.txt`）演示完整管道与真实产出，
> 不是平台固定测试案例，也不是任何预置答案。正式案例由 `/input` 提供，运行时按同一流程处理。
> 全部产物由本目录脚本实际运行生成（Python 3 标准库）。

## 1. 演示输入

`demo/input.txt`（两段，579 字符）：一段讲金属离子亲和力（含 Ca2+/Mg2+、否定与转折、引用 [1]），
一段讲结合能计算（含 ΔG 公式、298 K、B3LYP/6-31+G(d)、2-3 kcal/mol）。

`demo/term_table.json` 锁定 5 个术语（T01 额外登记 `target_variants` 用于漂移检测）。

## 2. 实际执行的命令

```bash
python3 prepare_case.py --text demo/input.txt --case-id demo-001 --work-dir demo/work
cp demo/term_table.json demo/work/term_table.json
cp demo/translations.json demo/work/translations.json
python3 assemble_result.py --work-dir demo/work --out demo/output/result.json
```

## 3. 实际产出（`demo/output/result.json`）

```json
{
  "case_id": "demo-001",
  "status": "success",
  "status_reason": "共 2 段，已译 2 段；自检全部通过。",
  "bilingual": "2 段（逐段 source_text / translation / confidence / basis）",
  "term_table": "5 条",
  "segmentation": "2 条",
  "evidence": {
    "metrics": {
      "term_consistency_rate": 1.0,
      "paragraph_completeness_rate": 1.0,
      "number_preservation_rate": 1.0,
      "citation_preservation_rate": 1.0,
      "relation_score": 1.0,
      "quality_score": 100.0
    }
  }
}
```

完整 `bilingual`、`term_table`、`segmentation` 与自检明细见
`demo/output/result.json`、`demo/output/self_check.json`。

## 4. 反例（校验器确实能抓错）

在副本上把 P1 的「金属离子亲和力」改成「金属离子结合力」，并删去 P2 的「在 298 K 下」：

| 检查 | 结果 |
|------|------|
| `status` | `partial`（不再误判 `success`） |
| `status_reason` | 自检未通过项：`['numbers', 'terms']`，需修正后重跑 |
| `terms.problem_terms` | `T01 metal ion affinity → 金属离子亲和力`（锁定译名缺失） |
| `numbers.missing_numbers` | `['298']` |
| `quality_score` | 89.67 |

漏译一段时，`paragraphs.completeness_rate < 1`、`missing_ids` 给出段号、`status=partial`。

## 5. 这说明了什么

- 管道可从「原始文本」一步走到「契约化 result.json + 可复跑自检报告」，不靠 Agent 自觉；
- 术语/数字/引用/段落/关系五类问题都有确定性检测，且能给出**可量化指标**；
- 自检不通过时状态自动降级为 `partial`，不会把带病译文标成 `success`。

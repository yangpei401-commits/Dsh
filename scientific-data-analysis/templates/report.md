# 数据分析报告 — {{title}}

- case_id：`{{case_id}}`
- 状态：`{{status}}`
- 生成时间：`{{generated_at}}`
- 数据来源：`{{data_source}}`

## 1. 摘要

{{summary}}

## 2. 任务与数据字典

{{task_summary}}

| 字段（原始名） | 规范名 | 类型 | 单位 | 说明 |
|---|---|---|---|---|
{{field_dictionary}}

- 输入文件指纹：{{input_fingerprints}}
- 字段/契约核对结果：{{schema_check}}

## 3. 清洗账本摘要

| 步骤 | 规则 | 行数变化（前→后） | 受影响列 | 理由 |
|---|---|---|---|---|
{{cleaning_ledger}}

清洗前后关键统计量对比：

{{cleaning_impact}}

## 4. 统计方法、前提与结果

| 分析 | 方法 | 前提校验 | 结论 |
|---|---|---|---|
{{methods_table}}

{{statistics}}

## 5. 图表

{{figures}}

## 6. 质量检查与可复算性

{{quality_checks}}

- 输出契约覆盖：{{contract_coverage}}
- 复算入口：`{{script}}`；日志：`run.log`；结构化结果：`result.json`

## 7. 异常说明与不确定性

{{anomalies}}

{{uncertainty}}

## 8. 局限性

{{limitations}}

## 9. 结论与建议

{{conclusions}}

## 10. 口径与版本

- 分析脚本：`{{script}}`
- 依赖版本：`{{dependencies}}`
- 复现：见 `run.log` 与 `result.json`

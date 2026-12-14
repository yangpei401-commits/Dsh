# 数据分析报告 — {{title}}

- case_id：`{{case_id}}`
- 状态：`{{status}}`
- 生成时间：`{{generated_at}}`
- 数据来源：`{{data_source}}`

## 1. 任务与数据字典

{{task_summary}}

| 字段（原始名） | 规范名 | 类型 | 单位 | 说明 |
|---|---|---|---|---|
{{field_dictionary}}

## 2. 清洗账本摘要

| 步骤 | 规则 | 行数变化（前→后） | 受影响列 | 理由 |
|---|---|---|---|---|
{{cleaning_ledger}}

清洗前后关键统计量对比：

{{cleaning_impact}}

## 3. 统计方法、前提与结果

{{statistics}}

## 4. 图表

{{figures}}

## 5. 质量检查

{{quality_checks}}

## 6. 异常说明与不确定性

{{anomalies}}

{{uncertainty}}

## 7. 口径与版本

- 分析脚本：`{{script}}`
- 依赖版本：`{{dependencies}}`
- 复现：见 `run.log` 与 `result.json`

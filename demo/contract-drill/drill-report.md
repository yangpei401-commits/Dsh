# 契约级端到端演练报告（本地 mock，不是官方 Harness）

目的：验证 SKILL.md 不只产出"好笔记"，还能按 Harbor 运行时契约完成 `case.json → output_contract → result.json` 闭环。

## 输入

- `input/case.json`：`case_id=mock-contract-001`，`output_contract=["summary","research_question","methods","key_findings","limitations","anchors"]`
- `input/task.md`：章节对齐总结，逐条带锚点
- `input/materials/mock.txt`：合成示例论文文本（代替 PDF 文本层）

## 六步执行结果

| 步骤 | 结果 |
|---|---|
| 0 输入识别 | output_contract 判定为字段名列表；任务类型=总结/结构化；初始 status=in_progress |
| 1 章节骨架 | `extract_structure.py` 产出 8 条：abstract/1/1.1/2/3/3.1/4/conclusion |
| 2-3 抽取与字段化 | 5 条知识点；契约字段均置于 result.json 顶层 |
| 4 锚点校验 | L1 5/5=100%；L2 5/5=100%；L3 因中文笔记对英文原文转 needs_review |
| 5 输出 | result.json + notes.md；status 改为 success |

## 契约检查

- output_contract 缺失字段：**无**
- case_id 一致：**是**
- status 为合法终态：**是**
- `sources`/`uncertainty`/`change_log`：**齐全**

## 额外压力测试与修复

quote 含图表编号而 content 不含时（如 quote=`Table 1 reports 98% accuracy`，content=`准确率 98%`），原脚本会误报 `number_mismatch: ['1']`。已修复：数值比对前剔除 `Table/Figure/Fig./表/图/式` 编号。修复后该用例通过，mock 与 LIGO 回归均保持 L1/L2=100%。

## 边界

本演练使用合成输入，未模拟扫描件/OCR、真实模型请求耗时或平台隐藏案例；结论仅证明本地契约流程与工具链可运行。

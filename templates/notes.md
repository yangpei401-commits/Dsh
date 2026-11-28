# 结构化笔记输出模板（notes.md）

> 填充说明：`{{ }}` 为占位符；`status`/`confidence`/`type` 取值见 references/field-schema.md。锚点写法见 references/anchor-format.md。本文件为模板，不预置任何论文答案。

# {{论文标题}}

- 作者：{{authors}}
- 年份：{{year}}　出处：{{venue}}　DOI：{{doi}}　语言：{{language}}
- 运行状态：{{status}}　（success / partial / cannot_judge / refused）

## 一、研究概览（论文卡片）

| 字段 | 内容 |
|---|---|
| 研究问题 | {{research_question}} |
| 对象与数据 | {{objects_data}} |
| 方法（含条件） | {{methods 列表，逐条带锚点}} |
| 主要发现 | {{key_findings 列表，逐条带锚点}} |
| 结论 | {{conclusions 列表}} |
| 局限 | {{limitations 列表，标注作者自述/观察所得}} |
| 前提与适用范围 | {{preconditions_scope 列表}} |

## 二、章节骨架与对齐摘要

{{对每个 section_skeleton 条目：}}

### {{section_id}} {{title}}（{{page_start}}起，{{extraction_basis}}）

- 目的：{{purpose}}
- 方法：{{method}}
- 结果：{{result}}
- 结论/局限：{{conclusion_limitation}}
- 承接：{{follows_from}}
- 关键锚点：{{key_anchors}}

## 三、知识点条目

| id | 类型 | 内容 | 锚点 | 状态/置信度 |
|---|---|---|---|---|
| {{kp-001}} | {{type}} | {{content}} | {{anchor}} | {{status}}/{{confidence}} |

> 术语归一化：{{glossary 或说明“无歧义术语”}}

## 四、证据与边界

- 未报告：{{原文未报告的内容}}
- 无法判断：{{材料不足以判断的内容}}
- 材料冲突：{{原文内部矛盾，保留双方并说明}}
- 机器可判定字段：{{列表}}
- 必须人工确认字段：{{列表}}

## 五、变更记录

{{change_log}}

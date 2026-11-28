# 字段字典（Field Schema）

本字典定义结构化笔记的两类核心对象：**论文卡片**与**知识点条目**。字段命名稳定，便于同一领域多篇论文并排比较与程序化检索。所有 `*_status` 字段取值见文末枚举。

## 1. 论文卡片 `paper_card`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `title` | string | 是 | 论文标题，原文原样 |
| `authors` | string[] | 是 | 作者列表（原文顺序） |
| `year` | string | 否 | 发表年份 |
| `venue` | string | 否 | 期刊/会议/预印本 |
| `doi` | string | 否 | DOI（仅当原文给出） |
| `language` | string | 是 | 原文语言 |
| `research_question` | string | 是 | 研究问题（一句话，含对象与目标） |
| `objects_data` | string | 是 | 研究对象、数据、样本及其规模/来源 |
| `methods` | object[] | 是 | 方法清单，见下方 methods 子字段 |
| `key_findings` | string[] | 是 | 主要发现（每条可回原文） |
| `conclusions` | string[] | 是 | 结论 |
| `limitations` | string[] | 是 | 作者自述局限 + 观察到的局限，区分标注 |
| `preconditions_scope` | string[] | 是 | 让结论成立的前提条件、假设、适用范围、统计口径 |
| `section_skeleton` | object[] | 是 | 章节骨架，见下方 skeleton 子字段 |
| `glossary` | object[] | 否 | 术语/缩写/同义表述映射 |
| `figure_table_index` | object[] | 否 | 图/表索引（编号、标题、页码、被哪些结论引用） |

### `methods[]` 子字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `name` | string | 方法/工具/模型名 |
| `condition` | string | 关键参数、假设、阈值、软件版本 |
| `anchor` | string | 锚点（见 anchor-format.md） |
| `status` | string | confirmed / inferred / uncertain |

### `section_skeleton[]` 子字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | 章节编号（原文编号或推断编号，如 `§2.3`） |
| `title` | string | 原文章节标题（无标题则写“（无标题）”） |
| `level` | int | 层级（1=一级，2=二级……） |
| `page_start` | string | 起始页码 |
| `role` | string | 该章作用一句话 |
| `follows_from` | string | 承接上一章哪个问题/结论 |
| `extraction_basis` | string | `heading`（来自标题）或 `inferred`（内容推断） |

### `glossary[]` 子字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `canonical` | string | 规范写法（主条目） |
| `aliases` | string[] | 别名：缩写、全称、同义表述 |
| `first_anchor` | string | 首次定义位置的锚点 |

## 2. 知识点条目 `knowledge_points[]`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `id` | string | 是 | 稳定 id（如 `kp-001`） |
| `type` | string | 是 | concept / variable / method / finding / conclusion / limitation |
| `content` | string | 是 | 条目内容，用规范术语表述 |
| `anchor` | string | 是 | 来源锚点 |
| `quote` | string | 否 | 原文原句（尤其数值/变量/方法条件） |
| `related_terms` | string[] | 否 | 别名与关联术语 |
| `confidence` | string | 是 | high / medium / low（依据是否为原文明示） |
| `status` | string | 是 | confirmed / inferred / uncertain / conflict / not_reported |
| `section_ref` | string | 否 | 所属章节 id |

## 3. 章节对齐摘要 `section_summaries[]`

| 字段 | 类型 | 说明 |
|---|---|---|
| `section_id` | string | 对应 `section_skeleton.id`，两者必须一一对应 |
| `purpose` | string | 该章目的 |
| `method` | string | 该章方法 |
| `result` | string | 该章关键结果（含图表号） |
| `conclusion_limitation` | string | 该章结论/局限及其前提 |
| `key_anchors` | string[] | 该章关键结论的锚点列表 |

## 4. 状态枚举

- `status`（运行状态）：`success` / `partial` / `cannot_judge` / `refused`
- `*_status`（事实状态）：`confirmed`（原文明示）/ `inferred`（由原文合理推断）/ `uncertain`（不确定）/ `conflict`（材料矛盾）/ `not_reported`（原文未报告）
- `confidence`：`high` / `medium` / `low`
- `type`：`concept` / `variable` / `method` / `finding` / `conclusion` / `limitation`

## 5. 机器可判定 vs 人工确认

- 机器可判定：章节结构、标题、页码、锚点存在性、数值是否与原文一致、字段是否齐备。
- 必须人工确认：结论性概括是否忠实、局限判断是否公允、术语归一化是否合理、承接关系是否准确。输出时在 `human_confirm_required` 列出。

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
| `anchor` | string | 是 | 来源锚点；跨章节综合优先用 `;` 连接多个真实锚点 |
| `supporting_anchors` | string[] | 否 | `anchor="synthesized"` 时必填：组成该综合结论的源锚点列表 |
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

- `status`（运行状态）：`in_progress`（进行中，过程占位）/ `success`（核心路径完成、契约字段均有实质内容；未报告字段写“未报告”并列入 `uncertainty`，不适用字段写“不适用：原因”）/ `partial`（契约字段保留但有实质空缺或核心路径未完成）/ `cannot_judge` / `refused`。可选增强未做不影响 `success`/`partial`。**最终提交不得停留在 `in_progress`**。
- `*_status`（事实状态）：`confirmed`（原文明示或源锚点完整的综合）/ `inferred`（由原文合理推断）/ `uncertain`（不确定）/ `conflict`（材料矛盾）/ `not_reported`（原文未报告）/ `possible_duplicate`（疑似重复，待确认）
- `confidence`：`high` / `medium` / `low`
- `type`：`concept` / `variable` / `method` / `finding` / `conclusion` / `limitation`

## 5. 机器可判定 vs 人工确认

- 机器可判定：章节结构、标题、页码、锚点存在性、数值是否与原文一致、字段是否齐备。
- 必须人工确认：结论性概括是否忠实、局限判断是否公允、术语归一化是否合理、承接关系是否准确。输出时在 `human_confirm_required` 列出。

## 6. `output_contract` 字段映射

契约字段名不必与本 Skill 默认字段同名。按字段名语义映射到已抽取内容，不因名称不同而留空：

| 契约字段名（含常见变体） | 填充来源 |
|---|---|
| `summary` / `abstract` / `summary_zh` | 章节对齐摘要的压缩版，保留关键锚点 |
| `research_question` / `question` / `objective` | `paper_card.research_question` |
| `methods` / `methodology` / `approach` | `paper_card.methods[]`，含条件与锚点 |
| `results` / `key_findings` / `findings` | `paper_card.key_findings[]` |
| `conclusions` / `conclusion` | `paper_card.conclusions[]` |
| `limitations` / `limitation` | `paper_card.limitations[]` |
| `anchors` / `evidence` / `citations` | 从 `knowledge_points[].anchor` 汇总去重，保留对应关系 |
| `answer` / `answers` | 问答任务：逐问回答，答案内嵌锚点 |
| `translation` / `translated_text` | 翻译任务：译文，标注"供参考，以原文为准" |
| `claims` / `verifications` | 核验任务：逐论断给 supported/refuted/cannot_judge + 证据锚点 |
| `knowledge_points` / `concepts` / `terms` | 知识点条目或术语表 |

### 6.1 字段最低内容标准

字段“非空”不等于合格。交付前逐项达到下列最低标准：

| 字段 | 最低内容要求 |
|---|---|
| `summary` | 研究问题 + 方法 + 关键结果 + 结论/适用范围 |
| `research_question` | 研究对象 + 目标 + 待解决问题 |
| `methods` | 方法名 + 核心思想 + 关键条件/参数 + 锚点 |
| `key_findings` / `results` | 数值或趋势 + 指标 + 对比基准 + 实验条件 + 锚点 |
| `conclusions` | 明确论断 + 成立前提/适用范围 + 证据锚点 |
| `limitations` | 具体局限，区分作者自述与读者推断；禁止只写“仍需进一步研究” |
| `anchors` / `evidence` | 每条硬事实能解析到章节段落、表或图，而非笼统“原文提到” |
| `answer` / `answers` | 先直接回答，再给证据；不得用大段背景代替答案 |
| `translation` | 覆盖任务指定范围；不得用摘要代替翻译 |

字段对任务不适用时（例如纯翻译任务的 `research_question`），填 **“不适用：原因”**。这是有效处置，不是空字段；不得为凑字段写泛泛内容。

未识别字段：先按字段名语义选择最接近的内容；确实无法从原文获得时填 `null` 或"未报告"，并在 `uncertainty` 说明。**禁止省略契约字段，也禁止为凑字段编造内容。**

# 锚点格式（Anchor Format）

锚点用于把每条关键笔记指回原文的具体位置。统一使用紧凑字符串，锚点粒度与可核验性匹配：**硬事实（数值/变量/方法条件）必须精到段落、图表或公式**；概括性结论至少精到章节与段落。

## 1. 标准锚点写法

| 类型 | 格式 | 示例 |
|---|---|---|
| 章节段落 | `§{章节} ¶{段落} p.{页码}` | `§2.3 ¶2 p.7` |
| 图 | `图{N} p.{页码}` | `图3 p.9` |
| 表 | `表{N} p.{页码}` | `表2 p.8` |
| 公式 | `式({N}) p.{页码}` | `式(5) p.6` |
| 附录 | `§App.{编号} ¶{段落} p.{页码}` | `§App.A ¶1 p.12` |

- `¶` 表示该章节内第几个自然段（从 1 计数），供无页码的抽取结果使用。
- 页码缺失时（如部分预印本），保留 `§章节 ¶段落`，并把页码字段置空，不编造页码。
- 无章节编号的论文，用标题短名代替编号，如 `§Methods ¶3 p.5`。

## 2. 锚点校验规则

### 2.1 基本要求

1. 每个 `knowledge_points[]` 条目必须有 `anchor`；`paper_card.key_findings` 等硬事实字段逐条带锚点或引用对应 `knowledge_points[].id`。
2. 数值、变量、方法条件的 `quote` 必须与锚点处的原文一致（逐字核对）。
3. 一个锚点可被多条笔记引用，但每条笔记的锚点必须唯一指向其真正出处；禁止把整段"摘要"笼统当作出处。
4. 跨章节综合推断：优先把 2–4 个真实源锚点用 `;` 连接写入 `anchor`（如 `§2.2 ¶3 p.5; §3.1 ¶1 p.7`），每个源锚点都要通过 L1/L2。只有无法归到有限源段时才写 `anchor="synthesized"`，并必须在 `supporting_anchors` 列出各源锚点；不要放在 `related_terms` 里。

### 2.2 三级校验算法

#### Level 1 — 存在性校验（自动化）

权威实现：`scripts/verify_anchors.py`（命令：`python3 scripts/verify_anchors.py result.json paper.txt`）。依次校验：

1. **格式**：匹配标准锚点写法，含无页码形式（`§2.3 ¶2`）、CJK 章节名（`§摘要`）、罗马数字（`§V`）、附录（`§App.A`）、无 § 关键词（`摘要 ¶1 p.1`）。
2. **章节存在性**：`§章节` 必须在 `section_skeleton` 中（大小写不敏感）。
3. **页码有效性**：`p.页码` 在论文实际页数范围内（无页码则跳过）。
4. **图表存在性**：`图N`/`表N`/`式(N)` 在 `figure_table_index` 中。
5. **特殊锚点**：`synthesized`、`missing:图N` 判 `needs_review`（机器无法定位单一出处），**不算格式错误**。`synthesized` 必须同时提供 `supporting_anchors`，且这些源锚点逐个通过 L1/L2。
6. **多锚点**：用 `;` 分隔，逐个校验；这是跨章节综合的首选写法。

> `needs_review` 是**定位状态**，不是内容可信度。不要因为它把综合结论改成 `uncertain`，见 2.3 与 `SKILL.md` 第 4.5 节。

输出：`valid` / `invalid_format` / `section_not_found` / `page_out_of_range` / `figure_not_found` / `needs_review`。

#### Level 2 — 内容一致性校验（自动化）

权威实现：`scripts/verify_anchors.py`。规则：

1. **精确匹配**：`quote` 须出现在锚点位置的原文中。
2. **数值一致性**：`quote` 中的数值必须是 `content` 数值的**子集**（`content` 可含额外汇总数值，如把两个结果合并成一条时）。NFKC 归一化后再比对（处理 `10⁻²¹` 等上下标）。
3. **模糊匹配**（OCR/排版容错）：去空白、标点、大小写后匹配；或编辑距离 ≤ 3（短句）/ ≤ 5% 长度（长句）。

输出：`quote_verified` / `quote_verified_fuzzy` / `quote_mismatch`（含 `number_mismatch`）/ `quote_not_found`。

#### Level 3 — 语义相关性校验（需人工确认）

对无 `quote` 或概括性条目：
1. **关键词覆盖检查**：提取 `content` 中的核心名词/动词，检查是否在锚点位置原文中出现。
2. **语义一致性判断**：需人工或语义模型判断 `content` 是否忠实于原文含义。
3. **输出**：标记为 `semantically_consistent` / `needs_review`，后者加入 `human_confirm_required`。

### 2.3 校验结果处理

| 校验结果 | 处理动作 |
|---|---|
| `valid` + `quote_verified` | 通过，标 `status="confirmed"` |
| `invalid_format` | 修正锚点格式后重新校验 |
| `section_not_found` | 检查章节骨架是否完整，或锚点是否错误 |
| `page_out_of_range` | 修正页码或标 `status="uncertain"` |
| `figure_not_found` | 检查图表索引，或标 `anchor="missing:图N"` |
| `quote_mismatch` | 立即修正 `quote` 或标 `status="uncertain"` |
| `quote_not_found` | 重新定位锚点或标 `status="uncertain"` |
| `needs_review` | 若为 `synthesized`：核对 `supporting_anchors`，源锚点全过则保留 `confirmed`，源缺失才降 `uncertain`；其他情况加入 `human_confirm_required` |

## 3. 锚点不可用时的处置

- 无页码、无章节（如纯文本贴入）：用 `¶全文第N段` 或字符偏移近似定位，并在 `uncertainty` 说明定位方式。
- OCR 文本：锚点标注 `（OCR，供复查）`，提示可能错字错行。
- 图表公式缺失（PDF 未抽取到）：记 `anchor="missing:图N"`，在 `uncertainty` 写明“原文引用图N，但抽取结果缺失”，不臆造图内容。

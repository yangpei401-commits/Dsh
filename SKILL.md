---
name: paper-structured-notes
description: "把一篇真实科研论文/文献转化为与章节对齐、字段齐备、锚点可回链、可继续复用的结构化笔记。用于文献总结、论文笔记、结构化笔记、读论文、整理文献、paper notes、literature notes、summarize paper、reading notes 等任务。当用户提供论文 PDF/DOI/文本并要求总结、问答、提取、翻译、核验或知识结构化时激活。产出：章节对齐的摘要骨架 + 论文卡片 + 知识点条目 + 逐条锚点回链 + 诚实状态与不确定性记录。"
---

# 文献总结与结构化笔记（paper-structured-notes）

把一篇真实论文变成**可核验、可复用**的结构化笔记，而不是压缩后的通读摘要。核心是让每条关键结论都能回到原文的具体位置，让笔记的骨架跟随论文自身的章节与论证顺序。

## 四条硬性标准（每次输出前必须自检）

1. **对得上**：笔记骨架取自论文自身的章节标题与论证顺序，禁止套用“背景—方法—结果—结论”的通用模板。章节之间要保留“为解决什么问题→用了什么→得到什么→推出什么”的承接关系。
2. **留得住**：研究问题、数据、方法条件、主要发现、结论、局限全部入册，尤其要记录**让结论成立的前提条件与适用范围**（样本、假设、约束、统计口径）。
3. **找得回**：每条关键笔记都带锚点，指回原文的具体章节、段落、页码或图表，禁止只写“原文提到”这类笼统出处。
4. **用得上**：输出字段化、可检索、可跨论文比较；概念/变量/方法/结论拆成独立条目，处理术语、缩写与同义表述，避免重复或自相矛盾。

## 运行时约定（Harbor 契约）

- 输入：`/input/case.json` 与 `/input/task.md`，论文材料按题目给出（PDF 只给原始文件，无预提取答案层）。
- 工作目录：`/app/work`；最终结果与可编辑产物写到 `/app/output/`。
- 必须写 `/app/output/result.json`：包含 `case_id` 与 `case.json` 中 `output_contract` 定义的**全部字段**，并附 `status`、`sources`、`uncertainty`、`change_log`。
- 只依据实际读到的输入文件和原文，不依据错误领域标签补造数据；不虚构缺失的软件状态或科学数据。
- 执行预算：约 64 次模型请求、900 秒、单次响应（含推理）≤16384 tokens；据此尽早写出诚实的部分产物，再增量改进；产出失败要写清原因与可人工接管的位置。分配与降级见 `references/stability.md` 第 6 节；预算不足时优先保证 `case_id` + `output_contract` 全字段 + `status`/`uncertainty`/`change_log` 落盘。
- 脚本均为 python3 标准库实现，无第三方依赖；运行前无需 pip 安装。
- **脚本可选、可降级**：`scripts/` 仅用于加速与自检。若运行环境无 shell/python、或脚本执行失败，按本文件相同规则**手工完成**，不得因此中断、报错退出或声称无法完成；此时在 `change_log` 注明"脚本不可用，已手工执行"。

## 文件布局（相对本 Skill 根目录）

- `QUICKSTART.md`：30秒上手指南
- `references/field-schema.md`：字段字典（论文卡片/知识点/摘要/状态枚举）
- `references/anchor-format.md`：锚点格式与校验
- `references/self-check.md`：输出前自检清单
- `references/exception-handling.md`：异常文档形态处置（含10种细化场景）
- `references/discipline-templates.md`：学科定制字段模板（CS/物理/化学/生物）
- `references/innovation-boundary.md`：与现有方案的创新边界对比
- `references/extraction-patterns.md`：抽取句法模式表（研究问题/方法/数据/结果/结论，含非标准变体）
- `references/stability.md`：运行稳定性保障（幂等性/断点续传/缓存/增量更新）
- `templates/notes.md`、`templates/result.json`：输出模板
- `scripts/extract_structure.py`：章节骨架抽取（python3 标准库，无需安装）
- `scripts/verify_anchors.py`：锚点三级校验工具（可独立运行）
- `scripts/check_contract.py`：契约字段、空值、case_id 与最终状态校验
- `scripts/selftest.py`：离线自测（合成用例，验证章节识别与锚点校验）
- 本 Skill 安装于 `/skills/weekly-skill/`，以上路径均相对于该目录解析。

## 工作流（六步）

执行分两层，避免流程挤占内容：

- **核心交付路径（必须完成）**：第 0 步读契约并先落盘 → 第 2 步抽取任务所需内容 → 第 3 步填满全部契约字段 → 第 4 步完成 L1/L2 机器校验 → 第 5 步写 `result.json` 与 `notes.md`。
  - **总结/知识结构化**：第 1 步章节骨架、论文卡片核心字段、章节摘要均属核心。
  - **问答/翻译/提取/核验**：契约字段与证据锚点优先；第 1 步完整骨架、论文卡片和章节摘要降为可选，只保留定位答案所需的最小节段。
- **可选增强（预算充足再做）**：2.5 四要素汇总表、3.3 语义归并、完整图表索引、扩展术语表、L3 逐条人工复核。
- **预算不足时的取舍顺序**：`output_contract` 全字段有实质内容或明确的“不适用/未报告”说明 > 硬事实锚点通过 L1/L2 > 当前任务类型要求的论文卡片/章节摘要 > 知识点扩展 > 可选增强。可选增强未做不写入 `uncertainty`，只在 `change_log` 记“预算不足，已跳过”。

### 第 0 步 输入识别与边界确认

1. 读 `/input/case.json`：取 `case_id`、任务说明、`output_contract`。
2. **解析 `output_contract` 的形态**（它决定了最终 `result.json` 必须包含哪些字段）：
   - **字段名列表**（最常见）：如 `["summary","key_findings","limitations","anchors"]` → 逐个字段填充。
   - **JSON Schema / 字段对象**：含 `properties`、`required`、`type` → 按 schema 逐字段填充，类型与 schema 一致，`required` 字段一个不能少。
   - **空 / 缺失**：按本 Skill 默认字段骨架（`paper_card` + `section_summaries` + `knowledge_points`）输出。
   - 无论哪种形态，最终 `result.json` = `case_id` + `output_contract` 全部字段 + 追加 `status`、`sources`、`uncertainty`、`change_log`；某字段确实无法获取时**不得省略**，填 `null` 或"未报告"并在 `uncertainty` 注明原因。
3. 读 `/input/task.md`，提取**全部任务要求**（不要求单选），形成“主任务 + 子任务”清单（见下方表格），逐项明确覆盖范围与证据。
4. 定位论文材料文件，用文本工具抽取全文。识别文档形态并据此选策略（见 `references/exception-handling.md`）：
   - 文字型 PDF → 直接用 pdf-text-tool 抽取；
   - 扫描件/图片型 → 先 pdf-render-tool 渲染，再 ocr-tool，标注 OCR 不确定处；
   - 双栏排版 → 按栏提取后核对阅读顺序，防止错序拼接；
   - 加密/权限受限 → 记录“无法读取”，不臆造内容；
   - 超长文 → 分块，逐章处理，记录预算消耗。
5. 写第一版 `/app/output/result.json`（只含 `case_id`、`status="in_progress"`、已解析到的 `output_contract` 字段名、空结果占位），保证中途失败也有可交产物。

#### 任务能力与多标签路由（决定后续步骤侧重）

| 任务能力 | 识别信号（task.md 动词/关键词） | 产出重点 | 锚点要求 |
|---|---|---|---|
| 总结/结构化 | 总结、结构化、笔记、summarize、notes | 完整六步：骨架 + 论文卡片 + 知识点 | 每条硬事实带锚点 |
| 问答 | 回答、问答、answer、为什么、是否 | 直接回答每个问题，答案逐条带锚点；不必强行铺章节骨架 | 每条答案回原文位置 |
| 翻译 | 翻译、translate | 忠实翻译；`language` 记原文语言；译文标"供参考，以原文为准" | 每段译文的原文段落定位 |
| 提取 | 提取、列出、extract | 只提取指定字段（变量/方法/数值/图表），逐条带锚点 | 字段↔原文位置一一对应 |
| 核验 | 核验、验证、判断对错、verify | 逐条判断"原文是否支持该论断"，给结论 + 证据 | 每条判断依据的原文位置 |
| 知识结构化 | 知识结构化、知识点、概念体系、knowledge | 以知识点条目 + 术语归一化 + 关系组织为主，章节摘要为辅 | 每条概念/关系回原文位置 |

> 同一任务可叠加多种能力（如“总结并翻译”“提取后核验”）。先按 `output_contract` 确定必填字段，再把 task.md 中出现的每个动词/要求映射到一行；主任务决定整体结构，子任务补充字段和证据。多标签时先为每个要求交付**最小可核验结果**，再按预算加深，不要把一个子任务做到极深后才开始下一个。

判定规则：`output_contract` 优先；task.md 出现多个动词或明确要求时**全部执行**，不得只选一个。主任务通常是“总结/结构化”或第一个明确要求，其余为子任务。无法判定时默认按“总结/结构化”处理，并把不确定处写入 `uncertainty`。**任何组合都必须**：①回填 `output_contract` 全部字段；②关键结论带锚点；③未报告/无法判断/材料冲突写 `uncertainty`，不得写成确定事实。

### 第 1 步 建立章节骨架（对得上）

1. 从原文提取**真实的章节标题层级**（编号标题、`Abstract`、`Introduction`、`Methods`、`Results`、`Discussion`、`Conclusion`、附录等），不重命名、不合并、不套模板。
   - 章节编号体系均需支持：**阿拉伯数字**（`1 / 3.1 / 3.2.1`）、**罗马数字**（`I. / II. / VIII.`）、**中文编号**（`第2章` / `一、` / `（一）`）、**无编号关键词**（`Abstract / Conclusion / 摘要 / 结论`）。
   - 运行 `python3 scripts/extract_structure.py <论文文本文件>` 自动抽取骨架初稿（已实现三类识别，并过滤页眉、日期行、作者单位行等噪声）。脚本输出为 JSON，可直接作为 `section_skeleton` 初稿。
2. 人工核对脚本初稿：修正残留伪标题、补回漏检章节，并为每章定位起始页码/段落，生成最终 `section_skeleton`（章节清单 + 层级 + 页码 + 该章作用一句话）。
3. 标出章节间的**承接关系**：上一章的结论如何成为下一章的前提/输入。
4. 无显式标题的论文（部分领域）→ 按“导言/方法/结果/讨论”从内容推断切分，并在骨架里标注“切分为推断所得”。

### 第 2 步 逐章精读与抽取（留得住、找得回）

按骨架逐章抽取，每章产出四要素并**逐条带锚点**。抽取时按以下**句法模式与语义角色**识别：

> **语言适配**：下列句法模式以英文为例；中文论文用对应表述（"我们研究/提出/采用…""结果表明…""结论是…""局限在于…"）。他语种同理，按**语义角色**（目的/方法/结果/结论/局限）识别，不逐词匹配。识别不出显式句法时，从段落主旨推断该四要素，并在 `extraction_basis` 标 `semantic`（语义抽取），而非当成"确证事实"。

> 完整句法模式表（含非标准变体、实验条件完整性检查清单）见 `references/extraction-patterns.md`。执行时按下列要点抽取，不确定时查该表：

- **研究问题**：识别 "We study/investigate..."、"This paper addresses..."、"The goal is..." 等 → 输出 `研究对象 + 研究目标 + 待解决问题`。
- **方法**：识别 "We propose..."、"Our method is based on..."、"The algorithm consists of..." 等 → 输出 `方法名 + 核心思想 + 关键参数 + 假设条件`，每个参数单独成条带锚点。
- **数据/实验设置**：数据集、规模、划分、训练超参、硬件、评估指标、基线逐项成条带锚点（完整性清单见 references）。
- **结果**：识别 "Table X shows..."、"We achieve..."、"Compared to..."、"The results show..." 等 → 输出 `数值/趋势 + 指标 + 对比基准 + 图表号`，数值必须引用原文原句。
- **结论与局限**：识别 "In conclusion..."、"We show that..."、"Limitations..."、"However..."、"Future work..." 等 → 输出 `结论 + 成立前提 + 适用范围 + 局限`，局限区分"作者自述"与"观察所得"。

#### 2.4 表格与图的结果抽取（实验类论文核心）

正文未复述的表格/图数值不得遗漏：

1. 对正文引用的每个关键表/图，先读表题/图题，确认它支撑的结论，并登记 `figure_table_index`（`id`、`caption`、`page`、关键值 `key_values`）。
2. 结果表至少抽取：指标、本文数值、最强基线/对照、实验条件（数据集、样本、单位）；每项用 `表N p.X` 锚定。
3. 图中的明确标注数值可直接摘录；只有视觉趋势时写趋势并标 `status="inferred"`，**不得目测编造数值**。
4. 图表未被文本工具抽取到时，记 `anchor="missing:表N"` 或 `missing:图N`，在 `uncertainty` 说明，不得拿正文中的另一指标顶替。

#### 2.5 四要素汇总表（可选增强；预算紧张时跳过）

| 要素 | 抽取要求 | 校验要点 |
|---|---|---|
| 目的 | 该章要回答/解决什么，承接上一章的哪个问题 | 是否含2.1节模式 |
| 方法 | 具体方法、工具、参数、假设、数据与样本条件 | 参数是否逐条列出 |
| 结果 | 关键数值、表格、图的结论（注明图表号） | 数值是否有原文quote |
| 结论/局限 | 该章得出的判断、其成立的前提与适用范围 | 前提条件是否明确 |

锚点格式见 `references/anchor-format.md`，统一为 `§章节 ¶段落 p.页码`、`图N p.页码`、`表N p.页码`、`式(N) p.页码`。数值、变量、方法条件等"硬事实"必须引用原文原句或原表原图，禁止凭记忆转写。

### 第 3 步 字段化整理与知识点归并（用得上）

按 `references/field-schema.md` 组装：

1. **论文卡片** `paper_card`：标题、作者、年份、研究问题、数据、方法（含条件）、主要发现、结论、局限、前提条件/适用范围、术语表。
2. **知识点条目** `knowledge_points[]`：把概念、变量、方法、结论拆成独立条目，字段含 `id`、`type`、`content`、`anchor`、`quote`、`related_terms`、`confidence`、`status`。
3. **归并与归一化**：按以下**三级归并算法**处理重复与矛盾：

   **Level 1 — 字面归并（精确匹配）**
   - 规则：两个条目的 `content` 字段去除大小写、空格、标点差异后完全相同。
   - 动作：合并为一条，保留多个 `anchor` 到 `related_anchors` 列表。
   - 示例：`"d_model = 512"` 与 `"dmodel = 512"` → 归并为一条。

   **Level 2 — 别名归并（词典匹配）**
   - 规则：基于领域术语表或缩写表，识别全称/缩写/同义词。
   - 方法：
     1. 构建别名映射：`{canonical: [alias1, alias2, ...]}`，如 `{"模型维度": ["d_model", "dmodel", "model dimension"]}`。
     2. 对每条知识点，检查是否命中映射表；命中则归并到 `canonical` 条目。
     3. 新发现的别名追加到映射表，记录首次出现位置。
   - 动作：合并为一条，`related_terms` 记录所有别名，`glossary` 更新。
   - 示例：`"注意力头数 h=8"` 与 `"number of attention heads = 8"` → 归并。

   **Level 3 — 语义归并（可选增强；预算不足时保留多条并标 `possible_duplicate`）**
   - 规则：对未命中前两级的条目，计算语义相似度，超过阈值则归并。
   - 方法（按可用工具选择）：
     - **编辑距离**（无依赖）：计算两个 `content` 的 Levenshtein 距离，归一化后 > 0.8 则候选归并。
     - **词袋重叠度**：分词后计算 Jaccard 相似度，> 0.7 则候选归并。
     - **向量余弦相似度**（如有 embedding 工具）：计算向量余弦相似度，> 0.85 则候选归并。
   - 动作：候选归并需人工确认（加入 `human_confirm_required`），确认后合并；未确认则保留多条并标注 `status="possible_duplicate"`。
   - 示例：`"模型在EN-DE上达到28.4 BLEU"` 与 `"EN-DE任务BLEU分数为28.4"` → 候选归并。

   **矛盾处理**
   - 规则：两条知识点的 `content` 语义相反或数值冲突（如 `"accuracy=95%"` vs `"accuracy=85%"`）。
   - 动作：
     1. **保留双方**，不删除任何一条。
     2. 各条目标注 `status="conflict"`。
     3. 在 `uncertainty` 中记录：`{kind: "conflict", detail: "数值冲突", anchors: [...], values: [...]}`。
     4. 若能从上下文判断（如不同实验条件），在 `note` 字段说明差异原因。
   - 示例：正文报告 `"accuracy=95%"`，附录报告 `"accuracy=92%"` → 保留两条，标注冲突并说明可能原因（如正文为测试集、附录为验证集）。

4. **章节对齐摘要** `section_summaries[]`：每章一条，骨架与第 1 步完全一致。

### 第 4 步 锚点校验与自检（找得回）

锚点校验采用**三级自动化校验 + 人工复核**策略。先运行脚本做机器校验：

```bash
python3 scripts/verify_anchors.py <result.json> <论文文本文件>
```

脚本自动执行 Level 1（格式/章节/页码/图表存在性）与 Level 2（quote 精确·模糊·数值子集），并给出 Level 3 关键词覆盖初筛（跨语言时自动转 `needs_review`）。脚本输出 JSON 报告；据此修正后，再按下面规则人工复核。

#### 4.1 Level 1 — 存在性校验（机器可判定）

1. **锚点格式校验**：检查每条 `anchor` 是否符合 `§章节 ¶段落 p.页码` / `图N p.页码` / `表N p.页码` / `式(N) p.页码` 格式。
2. **章节存在性**：检查 `§章节` 是否在 `section_skeleton` 中存在。
3. **页码有效性**：检查 `p.页码` 是否在论文实际页数范围内。
4. **图表存在性**：检查 `图N` / `表N` / `式(N)` 是否在原文中实际出现（通过 `figure_table_index` 或全文搜索）。

输出：每条锚点标记 `valid` / `invalid_format` / `section_not_found` / `page_out_of_range` / `figure_not_found`。

#### 4.2 Level 2 — 内容一致性校验（机器可判定）

对带 `quote` 字段的条目：

1. **精确匹配**：在锚点位置（章节+段落）的原文中搜索 `quote`，要求完全匹配。
2. **模糊匹配**（OCR/排版误差容错）：
   - 去除空白、标点、大小写差异后匹配。
   - 编辑距离 ≤ 3 字符（短句）或 ≤ 5% 长度（长句）。
   - 数字单独校验：`28.4` vs `28.40` 视为一致，`28.4` vs `28.5` 视为不一致。
3. **数值一致性**：从 `quote` 中提取数值（正则 `\d+\.?\d*`），与 `content` 中的数值对比，要求一致。

输出：每条带 `quote` 的条目标记 `quote_verified` / `quote_mismatch` / `quote_not_found`，不一致的立即修正或标 `status="uncertain"`。

#### 4.3 Level 3 — 语义相关性校验（可选增强；不阻塞交付）

对结论性、概括性条目（无 `quote` 或 `quote` 为概括）：

1. **关键词覆盖**：检查 `content` 中的核心关键词（名词、动词）是否在锚点位置的原文中出现。
2. **语义一致性**：判断 `content` 是否忠实于锚点位置的原文含义（需人工或语义模型）。
3. **承接关系校验**：检查 `follows_from` 字段是否准确反映了与上一章的逻辑关系。

输出：语义相关性标记 `semantically_consistent` / `needs_review`，`needs_review` 的加入 `human_confirm_required`。L3 未做不把条目降为 `uncertain`；只在 `change_log` 记“预算不足，未做 L3 语义复核”。

#### 4.4 自检清单执行

跑 `references/self-check.md` 的四问清单，未通过的项目不要删，改写成明确的"未报告/无法判断/材料冲突"并写入 `uncertainty`。

#### 4.5 机器可判定 vs 人工确认

在输出中显式标注：
- **机器可判定字段**：章节结构、标题、页码、锚点存在性、数值是否与原文一致、字段是否齐备、`quote` 精确匹配。
- **必须人工确认字段**：结论性概括是否忠实、局限判断是否公允、术语归一化是否合理、承接关系是否准确、语义相关性。
- **跨章节综合结论**：`anchor="synthesized"` 触发的 `needs_review` 只表示“无法由单一原文位置核验”，**不等于内容不可信**。若 `supporting_anchors` 中每个源锚点均通过 L1/L2，且 `content` 写明推理链，可标 `status="confirmed"`、`confidence=high/medium`，不要降为 `uncertain`；只有源锚点缺失或推理跳跃时才标 `uncertain`。

### 第 5 步 输出

1. 写 `/app/output/result.json`：`case_id` + `output_contract` 全部字段 + `status`、`sources`、`uncertainty`、`change_log`、`machine_checkable`/`human_confirm_required`。
2. 写 `/app/output/notes.md`：人可读的结构化笔记（章节对齐摘要 + 论文卡片 + 知识点清单 + 锚点 + 状态），供复查与复用。笔记语言跟随 task.md，未指定时默认中文；`quote` 始终保留原文原句。
3. `status` 取值：`success`（核心路径完成，且 `output_contract` 全字段均有实质内容；原文未报告的字段须写“未报告”并列入 `uncertainty`，不适用字段写“不适用：原因”，不得留空）/`partial`（契约字段仍全部保留，但有字段只有 `null`/空值或核心路径未完成，写明缺口）/`cannot_judge`（材料不足无法判断）/`refused`（权限或格式原因拒绝，写明原因）。可选增强未做**不影响** `success`/`partial`，只记 `change_log`；最终不得停留在 `in_progress`。
4. 最终落盘后运行 `python3 scripts/check_contract.py /app/output/result.json /input/case.json`；若返回 `failed`，必须修复缺失字段、空值或状态不一致后再交付。
5. 复用标准库：详细字段字典、锚点格式、自检清单、异常处置见 `references/`；模板见 `templates/`；PDF 章节抽取脚本见 `scripts/`。

## 质量红线

- **不虚构**：没有读到的内容不写；数值、变量、方法条件必须有原文出处。
- **不套模板**：骨架必须来自论文自身章节；无章节的才允许按内容推断并显式标注。
- **不掩盖不确定**：未报告、无法判断、材料冲突必须显式写出，禁止写成确定事实。
- **不交预写答案**：正式测试案例由平台提供，本 Skill 只提供方法与模板，不预置答案。
- **尽早落盘**：每完成一步就更新 result.json，保证超时或中断时仍有诚实的部分产物。

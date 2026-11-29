---
name: literature-translation
description: 将科研文献（论文、综述、章节、摘要、图注、表格）翻译成可核验的双语对照译文，并以确定性脚本产出契约化的 result.json。强制术语表锁定与全篇/分区回填，保证同一术语在标题、摘要、正文、图注、结论中译名一致；按语义边界分段并处理跨页/跨栏/跨节接续，保证段落不漏、不重、不错位；保护数字、单位、公式、文献编号及否定/限定/因果让步关系；逐段输出原文—译文对齐并回指原文位置；给出术语一致率、段落完整率等可量化指标。触发：文献翻译、论文翻译、翻译这篇论文、双语对照、术语统一翻译、translate this paper、literature translation、paper translation。不用于纯润色、自由意译或观点摘要。
---

# 科研文献翻译（literature-translation）

把一篇**真实科研文献**翻译成"可直接核验"的双语对照结果，而不是给大意、摘要或改写。四个目标词：**术语稳、段落全、关系准、可核验**。

## 何时使用 / 何时不用
- **使用**：翻译论文、综述、章节、摘要、图注、表格；要求术语统一、双语对照、能回原文定位。
- **不用**：纯润色、自由意译、观点摘要（这些不需要段落对齐与术语锁定）。

## 输入与运行环境
- 必选：待翻译文本（PDF 或已抽取文本）；源语言与目标语言（默认 英文→中文）。
- 可选：已有术语表（`term_table`），用于接管/扩充。
- 运行时材料在 `/input`（`case.json`、`task.md`、原文 PDF）；工作目录 `/app/work`；结果写入 `/app/output/result.json`。路径不存在时从当前目录材料出发，**输出契约不变**。

## 输出契约（必须）
每个案例产出一份 `/app/output/result.json`（字段见 `output_schema.md`），至少包含三块，并保留 `case_id`：
1. **阅读/解析结果**：逐段双语对照 + 术语表 + 分段清单。
2. **证据与边界**：每段源定位（页码/节/段号），未报告项与不确定项，以及自检指标。
3. **运行状态**：`success` / `partial` / `cannot_determine` / `refused` + 原因 + 可人工接管位置。

> `case.json` 若带 `output_contract`，其要求的字段从 `/app/work/output_fields.json` 透传进 `result`；
> 不得用自定义字段替换或省略契约字段。

## 可执行管道（确定性步骤，优先使用）

Skill 自带三个仅依赖标准库的脚本，把"读材料→分段→自检→写契约"从自由发挥变成固定步骤：

| 步 | 命令 | 产出 |
|----|------|------|
| 1. 准备 | `python3 prepare_case.py --input-dir /input --work-dir /app/work` | `work/case_meta.json`、`work/segments.json`（逐段源文 + 空译文槽）、`work/term_table.json` |
| 2. 翻译 | Agent 按 Phase 1/3 填 `work/segments.json` 的 `translation/confidence/basis`（或写 `work/translations.json`） | — |
| 3. 组装 | `python3 assemble_result.py --work-dir /app/work --out /app/output/result.json` | `result.json` + `work/self_check.json`（含量化指标） |
| 4. 复核 | `python3 verify_translation.py --source S --target T --terms term_table.json --segments segments.json` | 独立可复跑的自检报告 |

若环境无 `pdftotext`，用 `--text 原文.txt` 传入已抽取文本。脚本失败时按 stderr 修正，**不要跳过自检直接写结论**。

## 核心原则（四字纲领）
- **术语稳**：同一术语在标题、摘要、正文、图注、结论中译名一致；术语表必须被真正执行（翻译后回填），不能只写在提示里。
- **段落全**：长文跨页、跨栏、跨节不丢段、不重段、不错位；段号与原文一一对应。
- **关系准**：指代对象、否定与限定、因果与让步、数字与单位、公式与文献编号都与原文一致。
- **可核验**：每段译文回指原文并说明译法依据；译不准处显式标注，不混在正文里含糊处理。

## 工作流（六阶段，按序执行，Phase 4 不可跳过）

### Phase 0 — 材料解析与结构识别
1. 运行 `prepare_case.py` 抽取**真实材料**（PDF 用 `pdftotext -layout`）；**不要凭文件名或标签脑补内容**。
2. 读取 `case_meta.json` 确认语言、原文路径与 `output_contract`；核对 `segments.json` 段数与标题识别是否正确。
3. 建立"结构地图"：`节标题 → 段落列表 → 页码/栏位`（`segmentation.json` 即分段清单）。
4. 扫描件 OCR 模糊、公式/表格为图片、参考文献无法解析——显式标记并进入 Phase 6，不跳过、不猜测。

### Phase 1 — 术语抽取与术语表锁定
1. 从标题、摘要、关键词、正文高频名词、图注中抽取领域术语。
2. 写入 `work/term_table.json`（格式见 `term_table_template.md`），每项含：`id`、`source_term`、`target_term`、`domain`、`first_locator`、`aliases`、`target_variants`（可选，用于漂移检测）、`status`。
3. 若用户提供术语表，以其为基准接管；冲突处标注"已覆盖"。
4. **锁定**：翻译开始后表内条目不得随意改写；新增术语必须先查证、登记，再用于翻译。
5. **全篇+分区回填**：译完后按 `term_table_template.md` 第 4 节扫描全文，把不一致译名统一为锁定译名，记录到 `changes.json`。

### Phase 2 — 语义分段（不按字数切）
1. `prepare_case.py` 已按**空行段落边界**切分，并识别标题段；单换行视为折行，不切段。
2. 处理**接续**：被页码/分栏/分节打断的同一段落，合并为一个逻辑段并把 `cross` 标为 `cross_page` / `cross_column` / `cross_section`，在 `locator` 记录跨页范围。
3. 段 ID 由 `prepare_case.py` 稳定分配（`P1`、`P2`…），与原文段落一一对应；不得增删或重排。
4. 携带**上下文**：翻译某段时始终带上"上一段尾句 + 本节标题 + 已锁定术语"。

### Phase 3 — 逐段翻译（保护优先）
1. 先做**保护层**：用占位符（`⟪P1⟫`、`⟪P2⟫`…）遮蔽原文中的
   - 数字与单位（`12.5 mmol/L`、`37 °C`）；
   - 公式与符号（`$E=mc^2$`、`$x_i$`）；
   - 文献编号（`[1]`、`[3,5]`、`(Smith et al., 2020)`）；
   - 专名（基因名、化学式、URL、DOI、机构名、注册号）。
2. 翻译时只译文字，占位符原样保留，译后回填。
3. 强制校验**关系**：
   - 否定与限定（not/no/never/may/might/typically/only/unless）——保留范围与力度；
   - 指代（this/it/they/the former）——必要时显式还原所指对象；
   - 因果/让步/转折（because/therefore/however/although/in contrast）——不颠倒、不削弱。
4. 每段译文附一句**译法依据**（如：术语按 T03；否定保留；公式 EQ3 原样保留）。
5. 译文写入 `segments.json` 的 `translation` 字段（或 `translations.json`）。

### Phase 4 — 自检与回填（必须执行）
1. 运行 `assemble_result.py`（内部调用 `verify_translation.py`），得到：
   - 术语一致性（全篇 + 分区 + 漂移）、数字/单位保持、引用保持、段落完整性、否定/限定/因果关系；
   - 量化指标：`term_consistency_rate`、`paragraph_completeness_rate`、`number_preservation_rate`、`citation_preservation_rate`、`relation_score`、`quality_score`。
2. 任何 `fail`（术语缺失/漂移/分区缺失、段落未译、数字或引用缺失）**必须先修正再重跑**，不把 fail 带进最终结果。
3. 按 `verification_checklist.md` 人工核对语义层（指代、语气、专业表述）。
4. 自检报告随结果产出（`work/self_check.json`），作为可核验证据。

### Phase 5 — 双语对齐输出
1. `assemble_result.py` 按 `output_schema.md` 生成 `result.json`：每段 `{para_id, source_locator, cross, source_text, translation, confidence, basis, uncertain_items}`。
2. 保留原文段落号，支持定位回看、逐段修改、引用核对。
3. `term_table`、`segmentation`、`self_check_report`、`uncertainty`、`changes`、`evidence` 一并输出。

### Phase 6 — 不确定性与异常处理
1. 区分四档：**确定**（confirmed）、**推测**（inferred）、**未定**（uncertain）、**无法判断**（cannot_determine）。
2. 规则：
   - 无法判断的事实不得写成确定事实；
   - 原文不可辨（OCR 模糊）→ 标 `[原文不可辨]`，不得编造；
   - 公式/表格为图片 → 保留原图引用 + 说明"未翻译/需人工"，不臆造内容；
   - 参考文献无法解析 → 原样保留原文并标注；
   - 原文残缺或语言混杂 → 按可辨部分翻译，缺口显式声明。
3. 每个异常写"可人工接管位置"（页码/段落/字段）。
4. 详见 `exceptions.md`。

## 强制规则（硬约束）
1. 永远先读真实材料，再翻译；不凭标签脑补内容。
2. 术语表一旦锁定，全篇统一；任何新增/覆盖必须登记。
3. 数字、单位、公式、文献编号原文照录，不换算、不省略、不改写。
4. 每段译文必须回指原文位置并给出译法依据。
5. 不确定/无法判断必须显式标注，禁止含混带过。
6. 不编造缺失的软件状态、数据或译文。
7. 部分完成时，明确写出完成边界与未完成原因。
8. 自检出现 `fail` 时先修正再输出，不得带病提交。

## 资源清单（与 SKILL.md 同级）
- `prepare_case.py` — 抽取原文 + 语义分段 + 生成工作文件
- `assemble_result.py` — 合并译文 + 校验 + 写契约化 result.json
- `verify_translation.py` — 确定性校验（含分区术语、漂移、量化指标）
- `term_table_template.md` — 术语表格式与锁定/回填规则
- `segmentation_rules.md` — 语义分段与跨页接续规则
- `verification_checklist.md` — 自检清单（人工核对项）
- `output_schema.md` — `result.json` 结构化输出契约
- `exceptions.md` — 异常与不确定性处理规则
- `EXAMPLE.md` — 端到端真实运行示例（示意数据，已标注）
- `README.md` — 使用与方法说明

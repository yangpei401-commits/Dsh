---
name: scientific-data-analysis
description: 当用户/任务交给 Agent 一批原始科研数据（CSV、TSV、Excel、SQLite 表）并给出数据分析需求，需要完成数据导入、字段核对、清洗、统计检验、可视化和报告生成的多步骤任务时使用。强制执行"每一步记录输入、规则、结果与失败状态"的可复现流水线，使汇总数字可回溯到代码与数据行，产出可复核、可复现、诚实标注不确定性的结果。
---

# 多步骤科研数据分析（Scientific Data Analysis）

本 Skill 把"导入 → 字段对齐 → 清洗 → 统计 → 可视化 → 报告"编排成一条可检查、可复现的流水线。它不是直接给出答案，而是强制 Agent 把每一步的**输入、规则、结果、失败状态**写下来，避免静默丢数据、口径漂移、数字与图形不同源、失败无法定位这四类典型失效。

## 0. 硬性规则（每次任务都遵守，违反即视为未完成）

1. **先读数据字典与约束，再动数据。** 执行前先读 `/input/task.md` 和 `/input/case.json`（或用户给的说明），提取：字段语义、单位、量纲、主键、分组变量、目标变量、完成标准、输出契约（output_contract）与证据范围。没有字典时先自己盘出字段并声明其为推断。
2. **读实际文件，不凭文件名或领域标签臆造内容。** 每个结论都来自实际读入的数据；发现数据与标签/字典不符时，以实际文件为准并记录差异。
3. **每一步记录：输入、规则、结果、失败状态、对行数与分布的影响。** 用 `scripts/datasteps.py` 的清洗账本（cleaning ledger）记录每一次增删改。
4. **不静默丢数据、不静默改异常。** 缺失值填补/删除、异常值判定、重复记录合并都要写明规则与优先级；被剔除的行要保留索引与原因，可回放。
5. **不编造软件状态或科学数据。** 缺失、异常、查询失败、无法解释的结果要**分别**说明；做不了的就说做不了，并给出部分结果与边界。
6. **每个汇总数字可回溯。** 报告正文中的数字必须来自代码计算结果（不是手敲），能定位到具体计算步骤与数据行。
7. **先保存诚实的部分成果，再增量完善。** 预算有限（见 §8），宁可交付"正确但不完整"，也不要交付"完整但算错"。

## 1. 输出契约（result.json）

每个案例最终在 `/app/output/` 下交付，至少包含：

- `result.json`：结构化结果，**必须**包含 `case_id` 与 `task.md`/`case.json` 里 `output_contract` 声明的**全部字段**（逐字段回填，缺一个都不算完成）。额外固定包含：
  - `status`：`success` | `partial` | `failed`
  - `main_results`：主结果（清洗后统计量、检验结论、模型指标、查询结果等）
  - `evidence`：证据与来源定位（用了哪些文件、哪些脚本、哪个日志、哪些数据行）
  - `quality_checks`：质量检查结果（行数变化、分布变化、假设检验、除零等检查）
  - `uncertainty`：不确定性说明（哪些结论受缺失/样本量/假设违背影响）
  - `changes`：变更记录（每一步做了什么、为什么）
  - `notes`：异常说明（缺失、异常值、失败查询、无法解释的结果、人工确认项）
- 用 `ds.load_case('/input/case.json')` 提取 `case_id` 与 `output_contract` 字段清单；用 `ds.write_result_json(...)` 写入（自动把 numpy/pandas 值转为严格 JSON，NaN→null）；最后用 `ds.check_result_coverage(result, case)` 自检 `complete == True`，缺字段就补齐，不得跳过。
- 可编辑产物：`report.md`（或要求的 Office 格式）+ 其渲染出的 PDF/PNG 预览、清洗后的表（CSV）、图（PNG）。
- 复现证据：原始数据快照、规则表、`run.log`（实际执行命令与输出）、分析脚本与版本（依赖及版本号）。

**部分结果必须标明边界**：哪些字段完成、哪些没做、为什么没做、要补齐需要什么。

## 2. 七阶段流水线与检查点

每个阶段结束时做一次**质量门（gate）**：不通过就停下修正，不要带着错误进入下一阶段。每阶段产物写入 `/app/work/`（过程）或 `/app/output/`（最终）。

### Phase 0 — 读取任务与盘点（Read & Inventory）

- 读 `task.md`、`case.json`；**先跑 `ds.selftest()`（或命令行 `python scripts/datasteps.py --selftest`）确认环境与解码原语可用**。
- 用 `ds.load_case('/input/case.json')` 提取 `case_id`、任务说明与 `required_fields`（output_contract 字段清单），把清单写入 `00_inventory.md` 作为逐项打勾的检查表（也可直接用 `templates/checklist.md`）。
- 盘点所有输入文件：路径、格式、大小、编码、工作表/表名。
- 写 `00_inventory.md`：任务摘要、文件清单、字段字典（原始名→规范名→类型→单位→来源）、已知约束、待澄清项。
- **Gate 0**：任务要求的所有字段/表/检查点是否都已定位？output_contract 字段是否已列出？

### Phase 1 — 导入与字段对齐（Import & Align）

- 用 `scripts/datasteps.py::read_table` 读入：自动检测编码（utf-8/utf-8-sig/latin-1/gbk）、分隔符、表头；Excel 多工作表；SQLite 多表。SQLite 另用 `ds.sqlite_schema(path)` 核对表名、列类型、非空与主键（数据库字段检查点）。
- 记录每张表：行数、列数、各列 dtype、示例值、空值数；用 `ds.inventory(df)` 生成列审计（含重复行数 `n_duplicate_rows`、以及 `likely_numeric_text` 标记“看起来是数值却存成文本”的列）。
- 识别并处理：字段名不一致、类型混淆（数字被读成字符串）、单位/量纲差异、跨表主键对不齐。产出**字段映射表**（raw name → canonical name → type → unit → source）。
- 写 `01_alignment.md` + 映射表。
- **Gate 1**：字典要求的字段是否齐全？类型是否正确？单位是否统一？

### Phase 2 — 清洗与异常处理（Clean & Anomaly）

用 `scripts/datasteps.py` 的 `CleanLedger`，按下列**固定优先级**执行，并记录每一步对行数、列数、分布的影响：

1. **重复记录**：先定义重复键（主键或全部列），再决定合并/保留首条/删除；记录删了几行、保留规则。
2. **类型纠正**：数字被读成字符串、布尔/类别编码混乱；按规则强制转换，转换失败的记录为异常。
3. **缺失值**：先统计每列缺失数与缺失模式；按规则填补（均值/中位数/众数/前向/领域默认值）或删除；**绝不默认静默删除**，删除要记录行索引与原因。
4. **异常值**：先定义检测方法（IQR=1.5、z-score>3、MAD、领域硬约束），再决定保留/标记/winsorize/剔除；记录阈值与命中行。
5. 每一步产出"清洗账本"：操作、规则、before/after 行数、受影响列、受影响行索引（`CleanLedger` 自动写入 `removed_row_indices` 与 `n_removed_indices`）、理由。
- 写 `02_cleaning.md`（含账本）+ 清洗后的表（CSV）。
- **Gate 2**：账本是否完整可回放？清洗是否改变了结论方向（对比清洗前后关键统计量）？

### Phase 3 — 统计分析与假设校验（Statistics & Assumptions）

- 按问题类型选方法：组间比较、相关、回归、分类/聚类、描述统计。选型依据见 `references/methods.md`。
- **先校验前提再下结论**：正态性（Shapiro-Wilk）、方差齐性（Levene）、独立性、样本量、多重比较校正（Bonferroni/Holm/FDR）。前提不满足时换非参数方法，或明确标注结论的适用边界。
- 报告效应量与置信区间，不只给 p 值；多组比较给事后两两比较与校正后 p。
- 用 `scripts/datasteps.py::compare_groups` / `correlation` / `ols` 等已验证实现，避免手算错误。
- 写 `03_statistics.md`：方法、前提检验结果、统计量、p 值、效应量、结论。
- **Gate 3**：前提检验是否真的做了？p 值/效应量与数据是否一致（抽查回溯）？

### Phase 4 — 可视化与图表选型（Visualize）

- 按数据形态与结论意图选图，规则见 `references/charts.md`：
  - 分布 → 直方图/箱线图；组间比较 → 箱线/小提琴/带误差棒的柱状图；关系 → 散点图；构成 → 堆叠柱/饼（谨慎）；时间 → 折线图；相关性 → 热图。
- 保证：坐标轴标签带单位、聚合层级与数据一致、误差棒与统计口径一致、不截断坐标轴掩盖差异、样本量标注在图上。
- 用 `scripts/datasteps.py` 的绘图函数生成，输出 PNG 到 `/app/output/figures/`，同时保留绘图代码。
- **Gate 4**：图形与 Phase 3 的数字是否同源一致？图例/单位/样本量是否正确？

### Phase 5 — 报告生成与数字回填（Report & Backfill）

- 用 `templates/report.md` 的模板生成报告，**正文所有数字从计算结果回填**（模板变量 ← 代码变量），表格与图同源；`ds.render_report` 发现占位符缺值会直接报错，不会静默留空。
- 报告必须包含：数据字典、清洗账本摘要、统计方法及前提、结果（数字+图）、质量检查、异常说明、口径与版本。
- 写 `report.md`；如任务要求 Office/幻灯片/图表格式，同时生成并渲染 PDF/PNG 预览。
- **Gate 5**：报告数字与 result.json、与表格/图是否逐项一致？

### Phase 6 — 产物封装与自检（Package & Self-check）

- 写 `result.json`（§1 的字段，全部回填），并用 `ds.check_result_coverage(result, case)` 校验 `complete == True`。
- 写 `run.log`：记录实际执行过的命令、关键输出、耗时、依赖版本（`ds.write_run_log(...)` 会写入 `dependency_versions()`）。
- 保留原始数据快照与脚本副本。
- **Gate 6（最终自检）**：对着 `templates/checklist.md` 与 task.md 的检查点逐条打勾；诚实标注 `status`（success/partial/failed）；不冒充。

## 3. 统计方法选择与前提校验（摘要）

完整表见 `references/methods.md`。要点：

- 两组连续变量比较：正态+方差齐 → Student t；正态+方差不齐 → Welch t；非正态 → Mann-Whitney U。
- 多组比较：正态+方差齐 → 单因素 ANOVA（事后 Tukey/校正 t）；否则 → Kruskal-Wallis（事后 Dunn/校正 Mann-Whitney）。
- 相关：双正态 → Pearson；否则 → Spearman。同时报 p 与置信区间。
- 回归：先看散点/残差，OLS 报系数、R²、调整 R²、残差 SE、系数 p 值与 CI；多重共线性/异方差要说明。
- 分类：k-NN/逻辑回归等报准确率 + 混淆矩阵 + 按类精度/召回，说明划分方式（分层/交叉验证）。

## 4. 图表选型（摘要）

完整规则见 `references/charts.md`。铁律：**图不能放大或掩盖差异**——误差棒、坐标轴起点、聚合层级必须与底层数据一致。

## 5. 异常与失败处理

完整清单见 `references/failures.md`。核心：遇到**空表、列缺失、类型不符、除零、编码错误、数据库连接失败、权限不足**时——

1. 识别并记录具体错误（不吞掉）。
2. 尝试可行的替代（换编码、换分隔符、重试连接、改用替代字段）。
3. 仍失败 → 产出部分结果 + `status=partial/failed` + 明确的失败原因与定位，**绝不编造数据补位**。

## 6. 脚本与资源

所有路径相对本 Skill 目录（安装后为 `/skills/weekly-skill/`；若装载在别处，用其所在目录替换）。文件清单：

| 文件 | 用途 |
|---|---|
| `scripts/datasteps.py` | 已验证的确定性原语：读表、盘点、清洗账本、组比较、相关、OLS、绘图、报告/result.json 写入、output_contract 校验、`--selftest` 自检。Agent 应优先调用，不要手写等价逻辑。 |
| `templates/report.md` | 报告模板，占位符用 `{{变量}}`，由 `render_report` 回填。 |
| `templates/result_schema.json` | result.json 结构与字段说明（示例值标为 example）。 |
| `templates/checklist.md` | Gate 0–6 逐条质量门检查表，复制到 `/app/work/checklist.md` 打勾。 |
| `references/methods.md` | 统计方法选型与前提校验细则。 |
| `references/charts.md` | 图表选型细则。 |
| `references/failures.md` | 异常/失败处理清单。 |
| `examples/minimal_example.py` | 最小调用示例（合成数据，示意输出）。 |
| `requirements.txt` | 依赖清单（核心依赖已预装；Excel 引擎为可选）。 |

使用方式（示例，正式结果以实际案例为准）：

```python
import sys; sys.path.insert(0, '/skills/weekly-skill/scripts')
import datasteps as ds

ds.selftest()                                        # 先自检环境（应全部 PASS）
case = ds.load_case('/input/case.json')              # case_id + output_contract 字段清单
df, meta = ds.read_table('/input/data.csv')          # 自动检测编码/分隔符/表头
inv = ds.inventory(df)                                # 列审计：缺失/重复/疑似数值文本
led = ds.CleanLedger(df.copy())                       # 清洗账本
led.coerce_numeric(['value'], reason='...')
led.drop_duplicates(subset=[...], keep='first', reason='...')
led.dropna(subset=[...], reason='...')
clean = led.df
res = ds.compare_groups(clean, group='species', value='petal_length')  # 自动前提检验+选方法
fig = ds.plot_group_comparison(clean, 'species', 'petal_length', '/app/output/figures/x.png')
result = ds.write_result_json('/app/output/result.json', case_id=case['case_id'],
                              status='success', main_results=res, evidence={},
                              quality_checks={}, uncertainty={}, changes=led.summary(),
                              notes={})
print(ds.check_result_coverage(result, case))        # 必须 complete == True
```

## 7. 诚实与不确定性

- 结论强度与证据匹配：能确证的写事实，推断的写推断，样本量不足/假设违背/缺失导致的不确定要标出。
- 涉及主观判断时写清：参考答案、来源定位、可接受范围、不确定性。
- 涉及数值/结构/操作时保留金标准、日志、版本。

## 8. 资源与预算约束

- 预算：约 64 次模型请求、900 秒、每次响应含推理 ≤16384 token。
- 策略：**先小样本验证管线（读 1 张表→清洗→算 1 个统计量），再跑全量**；先写 `00_inventory` 再逐步推进；发现某阶段耗时过长立即保存部分产物。
- 环境已预装 scientific-python（numpy/pandas/scipy/matplotlib）与 SQLite；`datasteps.py` 只用这些依赖与标准库 `sqlite3`。启动时跑 `python scripts/datasteps.py --selftest` 确认原语可用。
- 自检口径：`ds.write_result_json` 保证严格 JSON（NaN/Inf→null）；`ds.render_report` 对缺失占位符报错；`ds.check_result_coverage` 校验 output_contract 完整性。

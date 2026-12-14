# scientific-data-analysis — 多步骤科研数据分析 Skill

一个可被 Agent 调用的 Skill，把科研数据"导入 → 字段对齐 → 清洗 → 统计 → 可视化 → 报告"编排成**可检查、可复现**的流水线，强制每一步记录输入、规则、结果与失败状态，使汇总数字可回溯到代码与数据行。

## 1. 用途与适用条件

**适用**：科研人员交给 Agent 一批原始表（CSV/TSV/Excel/SQLite）加一句需求（缺失值/重复怎么处理、组间有没有差异、画什么图、写一份能进组会的说明）。

**不适用**：没有明确输入数据或完成标准的口头讨论；需要领域专属模型的场景（本 Skill 只做通用统计与可视化，不内置领域模型）；数据本身涉密且不允许落盘复算的场景。

## 2. 文件与路径

| 文件 | 用途 |
|---|---|
| `SKILL.md` | Skill 本体：触发条件、硬性规则、七阶段流水线、检查点 |
| `scripts/datasteps.py` | 确定性原语：读表、SQLite schema、盘点、清洗账本、组比较、相关、OLS、绘图、报告/result.json 写入、output_contract 校验、`--selftest` |
| `references/methods.md` | 统计方法选型与前提校验 |
| `references/charts.md` | 图表选型规则 |
| `references/failures.md` | 异常/失败处理清单 |
| `templates/report.md` | 报告模板（占位符 `{{变量}}` 由代码回填，缺值会报错） |
| `templates/result_schema.json` | result.json 结构与字段说明 |
| `templates/checklist.md` | Gate 0–6 质量门检查表 |
| `examples/minimal_example.py` | 最小调用示例（合成数据，示意输出） |
| `requirements.txt` | 依赖清单 |

## 3. 环境依赖与版本

- Python 3.10+，标准库 `sqlite3`。
- 科学栈：`numpy`、`pandas`、`scipy`、`matplotlib`（评测环境已预装 "scientific-python"）。
- 可选：读取 `.xls` 需 `xlrd>=2.0.1`；读取 `.xlsx` 需 `openpyxl`。缺失时 `datasteps.py` 会给出明确报错并建议转 CSV。
- 本地验证所用版本：numpy 2.5.3 / pandas 3.0.6 / scipy 1.15.1 / matplotlib 3.11.2。

## 4. 调用方式（Agent 视角）

Skill 装到 `/skills/weekly-skill` 后，Agent 按 `SKILL.md` 执行。启动先跑自检：

```bash
python scripts/datasteps.py --selftest
```

核心原语用法（路径按实际安装位置调整）：

```python
import sys; sys.path.insert(0, "/skills/weekly-skill/scripts")
import datasteps as ds

ds.selftest()                                          # 11 项自检，应全部 PASS
case = ds.load_case("/input/case.json")                # case_id + output_contract 字段清单
df, meta = ds.read_table("/input/data.csv")            # 自动检测编码/分隔符/表头
inv = ds.inventory(df)                                  # 字段盘点：缺失/重复/疑似数值文本

led = ds.CleanLedger(df.copy())                         # 清洗账本：每步记录规则、行数与被删索引
led.coerce_numeric(["value"], reason="数值化")
led.drop_duplicates(subset=["id"], keep="first", reason="按主键去重")
led.dropna(subset=["value"], reason="剔除缺失结果")
clean = led.df

res = ds.compare_groups(clean, group="species", value="petal_length")  # 自动 Shapiro/Levene + 选方法 + 事后校正
ds.plot_group_comparison(clean, "species", "petal_length", "/app/output/figures/p.png")
result = ds.write_result_json("/app/output/result.json", case_id=case["case_id"],
                              status="success", main_results=res, evidence={},
                              quality_checks={}, uncertainty={},
                              changes=led.summary(), notes={})
print(ds.check_result_coverage(result, case))          # 需 complete == True
```

SQLite 输入：`data, meta = ds.read_table("/input/db.sqlite")` 返回 `{表名: DataFrame}`，`meta["schema"]` 含列类型/非空/主键；也可单独调用 `ds.sqlite_schema(path)`。

## 5. 最小调用示例（示意输出，非正式案例结果）

**输入**：`iris.data`（UCI Iris，150 行，4 个数值特征 + 1 个类别列，无表头）。

**调用**：`examples/minimal_example.py` 展示了合成数据的完整调用链；对 Iris 的核心调用为 `ds.compare_groups(clean, "species", "petal_length")` 与 `ds.correlation(clean, ["sepal_length","sepal_width","petal_length","petal_width"])`。

**示意输出（示例，本地自验所得，非平台正式结果）**：

- 盘点：150 行 × 5 列，数值列 4 个、类别列 1 个，无缺失，重复行 0。
- 组比较 `petal_length` 按 `species`：三组 Shapiro-Wilk p = 0.055 / 0.158 / 0.110（均 >0.05，不拒绝正态），但 Levene p < 0.001（方差不齐）→ 选 Kruskal-Wallis，H 对应 p = 4.8e-29，ε² = 0.875，事后两两比较校正后 p 均 < 0.001；组均值 1.464 / 4.260 / 5.552。
- 相关 `petal_length` 与 `sepal_length`：Pearson r = 0.8718。
- 图：`figures/petal_length_by_species.png`（箱线图 + 抖动点，标注每组 n）。
- `result.json`：含 `case_id`、`status`、`main_results`、`evidence`、`quality_checks`、`uncertainty`、`changes`、`notes`。

## 6. 完成标准与自查

- 七阶段（Phase 0–6）每一阶段都通过质量门才进入下一阶段；`templates/checklist.md` 可逐条打勾。
- `result.json` 回填 `output_contract` 全部字段 + `case_id`；`ds.check_result_coverage` 的 `complete` 必须为 `True`。
- 报告数字由 `ds.render_report` 从计算结果回填（缺占位符会报错）；账本含 `removed_row_indices`，可回放。
- `ds.write_result_json` 输出严格 JSON（numpy/pandas 值转原生类型，NaN/Inf→null）。
- 缺失/异常/失败查询/无法解释的结果分别说明，`status` 诚实标注 `success/partial/failed`。
- 自查：`python scripts/datasteps.py --selftest` + 对照 `templates/checklist.md` 逐项打勾，抽查数字回溯到计算步骤与数据行。

## 7. 限制与失败处理

见 `references/failures.md`。核心：遇到空表、列缺失、类型不符、除零、编码错误、数据库连接失败、权限不足时——识别→记录→尝试替代→诚实降级，不吞错、不编造数据。`datasteps.py` 对列缺失、非数值 OLS 特征、n 不足、共线（`rank_deficient` 标记）等情况给出明确报错或标记，不静默产出 NaN 结论。

## 8. 维护信息

- 版本：1.1（本次提交，较 1.0 修复了数值强制转换/JSON 序列化/事后校正/图表样本量标注/账本索引记录等问题）。
- 来源：本次提交目录；脚本仅依赖 `SKILL.md` 声明的标准库与科学栈，无个人文件依赖。
- 复算：把 `run.log` 中的命令在相同依赖版本下重跑即可。

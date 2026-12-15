# scientific-data-analysis — 多步骤科研数据分析 Skill（v1.3）

把科研数据“导入 → 字段对齐 → 清洗 → 统计/建模 → 可视化 → 报告”编排成**可检查、可复算**的流水线。所有易错步骤由确定性原语完成，清洗有账本、统计先校验前提、图表带底层数据 CSV、`result.json` 回填 `output_contract` 全字段并保留输入 SHA256 与行级证据。

## 1. 用途与边界

**适用**：科研表格（CSV/TSV/Excel/SQLite）的字段核对、缺失/重复/异常清洗、组间与配对比较、相关、回归诊断、分类、聚类、图表与可复算报告。

**不适用**：原始影像/信号处理、深度学习训练、复杂抽样权重、混合效应/纵向模型（超出本 Skill 原语范围，须在 `uncertainty` 说明）。

## 2. 文件清单

| 文件 | 用途 |
|---|---|
| `SKILL.md` | Skill 本体：快速开始、硬规则、七阶段流程与质量门、异常处理、API 速查 |
| `scripts/datasteps.py` | 确定性原语 + `--selftest`（33 项） |
| `scripts/run_case.py` | Phase 0/1 启动器：文件哈希、case/task 读取、契约提取、表盘点、`00_inventory.md/json`、`run.log` 头 |
| `scripts/auto_analyze.py` | 一键探索性分析：描述/分组比较/相关/OLS 诊断/分类 CV/聚类/图表 + partial `result.json` + `report.md` + 契约唯一匹配回填 |
| `references/methods.md` | 方法选型、前提检验、效应量/CI、分类/聚类评估、回归诊断 |
| `references/charts.md` | 图表选型、误差口径、底层数据导出 |
| `references/failures.md` | 异常与失败处理、自救顺序 |
| `templates/report.md` | 报告模板（10 节，占位符缺失会报错） |
| `templates/result_schema.json` | `result.json` 字段样例（含 `provenance`、契约覆盖） |
| `templates/checklist.md` | Gate 0–6 检查表（含分类/聚类/诊断/图数据 CSV） |
| `examples/example_case/` | 合成示例案例（`case.json`、`task.md`、`data.csv`，含哨兵/重复/异常） |
| `examples/run_example.py` | 完整端到端示例：bootstrap → 账本清洗 → 检验 → 图 → `result.json` → `report.md` |
| `examples/minimal_example.py` | 最小 DataFrame 流程示例（合成数据） |
| `examples/benchmark_demo.py` | 本地合成数据对比 naive pandas 与 Skill（**非官方基线**，可复跑） |
| `examples/benchmark_result.json` | 上述本地基准的一次运行结果（示意） |
| `requirements.txt`、`LICENSE`、`CHANGELOG.md`、`GITHUB_URL.txt` | 依赖、许可、版本记录、公开链接 |

## 3. 环境依赖与版本

- Python 3.10+，标准库 `sqlite3`。
- 科学栈：`numpy`、`pandas`、`scipy`、`matplotlib`（评测环境 scientific-python 已预装）。
- 可选：`.xls` 需 `xlrd>=2.0.1`；`.xlsx` 需 `openpyxl`（缺失时给出明确报错并建议转 CSV）。
- 本地验证版本：Python 3.12.14 / numpy 2.5.3 / pandas 3.0.6 / scipy 1.15.1 / matplotlib 3.11.2。

## 4. 调用方式（Agent 视角）

```bash
# 0) 自检（33 项，应全部 PASS）
python /skills/weekly-skill/scripts/datasteps.py --selftest

# 1) 盘点输入并生成 inventory/契约清单
python /skills/weekly-skill/scripts/run_case.py --input /input --output /app/output --work /app/work

# 1b) 一键探索性分析（推荐先跑；典型 1–5 秒，自动落盘 partial 交付与图表）
python /skills/weekly-skill/scripts/auto_analyze.py --input /input --output /app/output --work /app/work

# 2) 完整示例（合成数据，输出到 /tmp/example_output）
python /skills/weekly-skill/examples/run_example.py /tmp/example_output

# 3) 本地基准（合成数据，明确非官方对照）
python /skills/weekly-skill/examples/benchmark_demo.py /tmp/benchmark_output
```

Python 原语（路径按实际安装位置调整）：

```python
import sys; sys.path.insert(0, "/skills/weekly-skill/scripts")
import datasteps as ds

case = ds.load_case("/input/case.json")          # case_id, required_fields, contract_source
df, meta = ds.read_table("/input/data.csv")      # 单表→DataFrame；多表/多 sheet→dict（first_table 取首表）
inv = ds.inventory(df)                           # 缺失/重复/疑似数值文本/缺失列
inv_sql = ds.sqlite_schema("/input/db.sqlite")   # 表/列类型/非空/主键
print(ds.detect_sentinels(df))                   # -999/-99/999/0 哨兵计数

led = ds.CleanLedger(df.copy())                  # 每步记录规则、行数、被删索引（保留原始索引）
led.replace_values("y", {-999: float("nan")}, reason="sentinel -999")
led.drop_duplicates(subset=["id"], keep="first", reason="dedup")
led.dropna(subset=["y"], reason="drop missing")
led.flag_outliers("y", method="iqr", k=1.5)      # 仅标记；也可 winsorize / drop_outliers
clean = led.df

res = ds.compare_groups(clean, "group", "y")     # Shapiro/Levene → t/Welch/MWU/ANOVA/KW + 效应量 + 事后
paired = ds.compare_paired(clean, "before", "after")
corr = ds.correlation(clean, ["x1", "x2"])        # r, p, 95% CI, 每对 n
reg = ds.ols(clean, "y", ["x1", "x2"])            # 系数/CI/R²/adj R² + 诊断(DW, BP, VIF, 条件数)
clf = ds.cross_validate_classifier(clean, "label", ["x1", "x2"], method="knn", folds=5)
clu = ds.kmeans(clean, ["x1", "x2"], n_clusters=3)

fig = ds.plot_group_comparison(clean, "group", "y", "/app/output/figures/y_by_group.png")  # 自动写 *_data.csv
result = ds.write_result_json("/app/output/result.json", case_id=case["case_id"],
                              status="success", main_results={"compare": res},
                              evidence={"files_used": ["data.csv"], "plot_data_csv": ["figures/y_by_group_data.csv"]},
                              quality_checks={}, uncertainty={}, changes=led.log, notes={},
                              provenance={"datasteps_version": "1.3"}, **contract_fields)
print(ds.check_result_coverage(result, case))     # complete 必须为 True
```

## 5. 示例与本地自验结果（示意，非平台正式结果）

- **`examples/run_example.py`**（合成数据）：28 行原始数据 → 账本 4 步清洗 → 25 行入组；Student t p=2.1e-19；`output_contract` 6/6 字段覆盖（complete=True）；生成 `result.json`、`report.md`、图 + 底层 CSV、`00_inventory.md`。
- **一键探索性流水线自验**：`scripts/auto_analyze.py` 在合成示例（0.9s）、Iris `.data`（1.35s）、混合目录（Concrete `.xls` + Iris SQLite + Wine `.data`，3 表 33 图，5.2s）上完整运行；对 Iris 示例任务自动唯一匹配 `accuracy=1.0`、`macro_f1=1.0` 并正确报告 `n_used` 缺失待人工核对；Wine 数值类别码（1/2/3）自动识别为分类目标且分类特征排除目标列（k-NN CV=0.961）。
- **UCI 同源自验（`selftest` 33/33 + e2e 26/26）**：
  - Iris（150 行）：k-NN 5 折 CV accuracy=0.960；逻辑回归留出 accuracy=1.000；KMeans k=3 silhouette=0.462；`compare_groups` 因 Levene p<0.001 选 Kruskal-Wallis（p=4.8e-29，ε²=0.875，组均值 1.464/4.260/5.552）。
  - Wine（178 行）：k-NN CV accuracy=0.961；逻辑回归留出 1.000；KMeans silhouette=0.285；ANOVA p=3.3e-36、η²=0.607。
  - Concrete（1030 行，`.xls` 多 sheet 自动识别）：OLS R²=0.6155、adjusted R²=0.6125；诊断 Durbin-Watson=1.281、Breusch-Pagan p<0.001、max VIF=7.49、条件数已报告。
- **本地合成基准**（`examples/benchmark_demo.py`，非官方对照）：naive pandas 将哨兵 -999 当数值，B−A 差值误差 40.45；Skill 账本处理后误差 0.0086；契约字段 2→5，前提检查 0→2，证据项 1→5，且多出图表与底层 CSV。

> 本地自验使用 UCI Machine Learning Repository 的 Iris、Wine、Concrete Compressive Strength 公开数据集；正式三案例由平台提供，本提交不包含正式数据或预制答案。

## 6. 评分维度 → 产物对照

| 维度 | 对应产物/机制 |
|---|---|
| 实际效果：任务完成度/正确性/完整性/可核验性 | 七阶段质量门；`run_case.py` 盘点与契约清单；`datasteps.py` 自动前提校验与检验/建模；图底层 CSV；`result.json` 契约覆盖 + `provenance`（SHA256/行数）+ `run.log` 捕获输出 |
| 使用增益：质量/效率/可验证性 | `run_case.py` 一步盘点省去反复读文件；确定性原语替代手写统计；`examples/benchmark_demo.py` 提供可复跑的本地对照（官方对照由平台生成） |
| 创新增益 | 账本式清洗 + 原始索引保持；契约文本/包装解析；前提驱动的自动检验选择；图-数同源 CSV；分类/聚类/回归诊断一体化原语 |
| 可靠体验 | 相对路径/单表接口/原始索引修复；异常表与清晰报错；33 项自检；编码/坏行/缺引擎/空表/零方差处理；`auto_analyze.py` 一步落盘早期 partial 交付 |
| 生态贡献 | README/SKILL/CHANGELOG/LICENSE/requirements；完整示例案例与一键脚本；可复跑基准与检查表 |
| GitHub 公开链接 | `GITHUB_URL.txt` 指向公开仓库目录，匿名可访问 |

## 7. 完成标准与自查

- `python scripts/datasteps.py --selftest` 全部 PASS（33 项）。
- 对照 `templates/checklist.md` 逐项打勾；`check_result_coverage(...).complete == True`（契约解析不到时会被标 False，必须人工核对）。
- 报告数字由 `render_report` 回填；`write_result_json` 输出严格 JSON（NaN/Inf→null）；图中标注 n 与误差口径，并保留 `*_data.csv`。
- 抽查 1 个数字能从 `result.json` → 图底层 CSV → 账本步骤 → 原始行索引回溯。

## 8. 限制与失败处理

见 `references/failures.md`。核心：识别→记录→尝试替代→诚实降级。已知限制：不含混合效应/纵向/生存分析/深度学习；不提供加权抽样；无 CJK 字体环境的中文图标签可能显示方框（会回退字体并提示）；Excel `.xls` 依赖 `xlrd`；Spearman 相关 CI 为基于 n 的近似。部分完成一律 `status="partial"` 并写明边界。

## 9. 维护信息

- 版本：**1.3**（2026-12-16）。变更见 `CHANGELOG.md`（新增 `auto_analyze.py`、`sqlite_query`、`describe_numeric`、`resolve_contract_fields`、`.data/.dat/.json` 输入、OLS RMSE/MAE、数值类别码分类/防泄漏、自检 33 项；v1.2 新增分类/聚类/回归诊断/配对/列联表/相关 CI/合并/schema/哨兵/契约文本解析/图表数据 CSV/`run_case.py`/完整示例/基准/许可）。
- 来源：本提交目录；脚本仅依赖声明的标准库与科学栈，无个人文件或凭证依赖。
- 复算：按 `run.log` 命令在相同依赖版本下重跑；示例数据与基准均为合成数据并已在文中标注。

## 10. 许可

MIT License（见 `LICENSE`）。

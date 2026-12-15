---
name: scientific-data-analysis
description: "科研数据多步骤分析 Skill：读取 CSV/TSV/Excel/SQLite，盘点字段与数据字典，按账本清洗缺失/重复/异常，校验统计前提（正态、方差齐、多重比较），完成分组比较、配对检验、相关、回归诊断、分类与聚类，生成带底层数据 CSV 的图、可回算报告与含 output_contract 的 result.json。适用于实验表格、组间差异、回归建模、分类聚类、数据库查询与组会报告；触发词 scientific data analysis, data cleaning, statistical analysis, regression, classification, clustering, reproducible report。"
---

# 科研多步骤数据分析 Skill（v1.3）

把「原始表 → 可交回的报告」拆成可审计的阶段，所有易错步骤由 `scripts/datasteps.py` 的确定性原语完成；不靠 Agent 手写 t 检验、清洗账本或 JSON 序列化。所有路径相对本 Skill 目录（安装后为 `/skills/weekly-skill`），运行产物写到 `/app/work` 与 `/app/output`。

## 快速开始

```bash
# 0) 环境自检（33 项，应全 PASS）
python /skills/weekly-skill/scripts/datasteps.py --selftest

# 1) 盘点 /input：文件哈希、case.json/task.md、output_contract、各表 inventory
python /skills/weekly-skill/scripts/run_case.py --input /input --output /app/output --work /app/work
#    → /app/work/00_inventory.md（读它开始分析）、00_inventory.json、result_skeleton.json（占位，勿提交）

# 2) 一键探索性分析（推荐先跑；自动落盘 partial 交付，省请求/省 token）
python /skills/weekly-skill/scripts/auto_analyze.py --input /input --output /app/output --work /app/work
#    → result.json（partial：描述统计/分组比较/相关/OLS 诊断/分类 CV/聚类 + 唯一匹配的契约字段）
#      report.md、figures/*.png + *_data.csv、run.log；work/auto_analysis.json
#    自动结果明确标注为探索性；随后按 task.md 核对目标变量、清洗规则与契约字段，写出最终 result.json

# 3) 需要精确控制时，在 /app/work/analysis.py 中 import datasteps as ds
#    （sys.path.insert(0, "/skills/weekly-skill/scripts")）：
#    df, meta = ds.read_table("/input/data.csv")      # 单表返回 DataFrame；多表/多 sheet 返回 dict，用 ds.first_table(data)
#    led = ds.CleanLedger(df); ...; clean = led.df        # 每步清洗都记账
#    res = ds.compare_groups(clean, "group", "value")      # 自动 Shapiro/Levene 选检验 + 效应量 + 事后
#    python /app/work/analysis.py

# 4) 收尾自检：契约覆盖 complete=True、run.log 有命令/输出/版本、报告数字来自 res
```

完整可运行示例：`python /skills/weekly-skill/examples/run_example.py /tmp/example_output`（合成数据，非正式案例）。

## 何时使用 / 边界

- 适用：实验或观测表格（CSV/TSV/Excel/SQLite）的字段核对、清洗、组间/配对比较、相关与回归、分类与聚类、图表与可复算报告。
- 不适用：原始影像/信号处理、深度学习训练、复杂调查加权抽样、独立重复测量的混合效应模型（超出本 Skill 原语范围，应明确写入 `uncertainty`）。
- 输入以 `/input/case.json` 与 `/input/task.md` 为准；字段含义、单位和输出契约以实际文件为准，不按领域标签猜数据。

## 硬规则

1. **不静默丢数据**：删除/截尾/填补/标记异常都经 `CleanLedger` 记录 reason、行数变化、受影响列、被删行索引（保留原始索引）。
2. **先校验前提再选检验**：`compare_groups` 内部按 Shapiro/Levene 自动选择 Student/Welch t、Mann-Whitney、ANOVA 或 Kruskal-Wallis；配对用 `compare_paired`。报告含效应量与 95% CI，不只 p 值。
3. **报告数字一律来自计算对象**：用 `render_report` 填模板，占位符缺失会直接报错；禁止手抄或改数。
4. **图与数字同源**：绘图原语自动把底层数据写成 `*_data.csv`；图中标注样本量 n 与误差棒口径。
5. **诚实状态**：`status` 只能 `success|partial|failed`；失败或未覆盖项写入 `notes`/`uncertainty`，`partial` 写明边界。
6. **契约闭环**：`result.json` 必须含 `case_id`、`status`、`main_results`、`evidence`、`quality_checks`、`uncertainty`、`changes`、`notes`（建议含 `provenance`）以及 `output_contract` 全部字段；`check_result_coverage(...).complete` 必须为 True。

## 七阶段流程（每阶段有门禁）

### Phase 0 — 盘点输入与契约（Gate：清单齐）
- 运行 `run_case.py` 或 `auto_analyze.py`，阅读 `/app/work/00_inventory.md`：文件 SHA256、表/工作表、列类型、缺失、唯一值、重复行、疑似数值文本列、哨兵值。
- `case = ds.load_case("/input/case.json")`：`case["required_fields"]`、`case["contract_source"]`（`case_json|task_md|none`）；解析不到时人工从 `task.md` 抄字段并写入 `notes`。
- `ds.discover_inputs("/input")` 可单独列文件；`ds.check_schema(df, 数据字典)` 核对缺列/多列/类型；`ds.sqlite_schema(db)` 核对主键/NotNull。
- `auto_analyze.py` 会对每个表自动生成描述统计、分组比较、相关、OLS 诊断、分类 CV、聚类与图表，并只在契约字段能唯一匹配时回填（`resolve_contract_fields`）；输出为 `status="partial"` 的探索性结果，必须按任务核对后更新。

### Phase 1 — 导入与字段对齐（Gate：字段语义明确）
- `df, meta = ds.read_table(path)`：支持 CSV/TSV/Excel/SQLite/JSON/JSONL（含 `.data`/`.dat`/`.tab`）；单表返回 DataFrame，多表返回 dict；meta 含 `encoding/delimiter/table/sheet/shape/warnings`；畸形 CSV 会重试跳过坏行或给出可读错误。
- `ds.first_table(data)` 从多表结果取第一张非空表；`ds.inventory(df)` 输出每列 dtype/kind/缺失/唯一/示例、缺失列汇总、重复行数；`ds.detect_sentinels(df)` 报告 -999/-99/999/0 等哨兵值。
- SQLite 查询用 `df_q, meta_q = ds.sqlite_query(db, "SELECT ... ")`（只允许 SELECT/WITH/PRAGMA/EXPLAIN，meta 记录 SQL 与行数）；跨表用 `ds.merge_with_report(left, right, on=..., how=...)` 并检查 `report` 的重复键/未匹配键；字段改名用 `led.rename_columns({...})`。

### Phase 2 — 清洗账本（Gate：无静默丢数据）
```python
led = ds.CleanLedger(df)
led.replace_values("y", {-999: np.nan}, reason="sentinel -999 means missing")
led.coerce_numeric(columns=["x1"])                 # 不传列时只转 >=90% 数值样文本列
led.drop_duplicates(subset=["id"], keep="first", reason="dedup by id")
led.dropna(subset=["group", "y"], reason="drop missing group/y")
led.flag_outliers("y", method="iqr", k=1.5)        # 只标记，不删行；加列 y_outlier
led.winsorize("y", lower=0.01, upper=0.99)          # 截尾替代删除
led.filter_rows(~led.df["y_outlier"], reason="exclude IQR outliers")  # 默认保留原始索引
clean = led.df; changes = led.log; summary = led.summary()
```
- 方法可选 `iqr` / `zscore` / `mad`；`drop_outliers` 仅在理由充分时使用。
- 记录清洗前后关键统计量对比（均值/中位数/缺失率/行数），判断是否改变结论方向。

### Phase 3 — 统计与建模（Gate：方法有依据）
| 任务 | 原语 |
|---|---|
| 分组描述 | `ds.describe_groups(df, group, value)` |
| 2 组/多组比较 | `ds.compare_groups(df, group, value, alpha=0.05, correction="bonferroni"|"holm"|"none")` → assumptions、效应量、事后两两（均值差/CI/Cohen's d 或 rank-biserial） |
| 配对比较 | `ds.compare_paired(df, before, after)` → 配对 t / Wilcoxon、d_z / r、CI |
| 分类×分类 | `ds.categorical_association(df, row, col)` → 卡方/Fisher、Cramér's V |
| 相关 | `ds.correlation(df, columns=None, method="pearson"|"spearman", nan_policy="pairwise"|"listwise")` → r、p、95% CI、每对 n |
| 回归 | `ds.ols(df, y, features)` → 系数/SE/t/p/CI、R²、adj R²，以及 `diagnostics`（残差 Shapiro、Durbin-Watson、Breusch-Pagan、VIF、条件数） |
| 分类 | `ds.train_test_evaluate_classifier(df, target, features, method="knn"|"logistic", test_size=0.2, random_state=42, k=5)`、`ds.cross_validate_classifier(...)` → accuracy、混淆矩阵、每类 P/R/F1、macro/weighted F1 |
| 聚类 | `ds.kmeans(df, features, n_clusters=3, random_state=42)` → labels、inertia、silhouette、centroids；`ds.elbow_curve(...)`；`ds.silhouette_score(X, labels)` |
| 标准化/划分 | `ds.standardize(X)`、`ds.stratified_split(y, test_size=0.2, random_state=42)`、`ds.classification_metrics(y_true, y_pred)` |

- 解释结果时同时写：方法、前提检验 p、效应量、CI、样本量。p 显著不等于效应大；大样本下 Shapiro 易拒绝，需结合 Q-Q 图与效应量判断。

### Phase 4 — 可视化（Gate：图-数一致）
- `plot_group_comparison(df, group, value, out)`：箱线图 + 抖动点 + 每组 n。
- `plot_distribution(df, column, out)`、`plot_bar_error(df, group, value, out, error="ci95"|"sd"|"se")`。
- `plot_scatter(df, x, y, out, color_by=None)`（缺失分组保留为 NA）、`plot_correlation_heatmap(df, columns=None, out=None, method="pearson")`（同时保存 `_corr_r/_corr_p/_corr_n.csv`）。
- `plot_residual_diagnostics(df, y, features, out)`（残差-拟合 + Q-Q）、`plot_qq(df, column, out)`。
- `plot_confusion_matrix(metrics, out)`、`plot_elbow_curve(curve, out)`。
- 所有带 `out` 的图自动写 `<stem>_data.csv` 保存绘图底层数值；中文列名自动回退 CJK 字体；`out` 可为相对文件名。

### Phase 5 — 报告与 result.json（Gate：契约全、数字同源）
```python
result = ds.write_result_json(
    "/app/output/result.json", case_id=case["case_id"], status="success",
    main_results={...}, evidence={"files_used": [...], "input_sha256": {...},
        "scripts": [...], "figures": [...], "plot_data_csv": [...], "log": "run.log"},
    quality_checks={"rows_before": ..., "rows_after": ..., ...},
    uncertainty={"items": [...]}, changes=led.log, notes={"items": [...]},
    provenance={"input_sha256": {...}, "datasteps_version": "1.3", "run_command": "..."},
    **contract_fields)
cov = ds.check_result_coverage(result, case)     # complete 必须为 True
ds.render_report("/skills/weekly-skill/templates/report.md", context, "/app/output/report.md")
ds.append_run_log("/app/output/run.log", "python /app/work/analysis.py", returncode=0, stdout="...")
```
- `result_schema.json` 给出字段样例；报告模板含摘要、数据字典、清洗账本、方法前提表、图表、质量检查、契约覆盖、异常/不确定性、局限性、结论与版本。
- `output_contract` 支持 dict、list、`{fields:...}/{required_fields:...}/{schema:{properties:...}}` 包装以及 `task.md` 文本（JSON 块或 bullet 列表）。字段找不到时 `contract_defined=False`，必须人工核对并在 `notes` 说明。
- `ds.resolve_contract_fields(case, result)` 可从已有结果按唯一键名/安全同义词（如 r2→r_squared、pval→p_value）尝试回填；多候选或缺失的字段列入 `ambiguous`/`missing`，**绝不编造数值**，需人工从 `main_results` 选择或重算。

### Phase 6 — 封装与自检（Gate：可复算）
- `python /skills/weekly-skill/scripts/datasteps.py --selftest` 全 PASS；`verify` 报告、`result.json`、图、CSV、`run.log` 均存在。
- 抽查 1 个数字，确认能从 `result.json` → 图底层 CSV → 账本步骤 → 原始行索引回溯。
- 保留 `00_inventory.md/json`、分析脚本、图与 `*_data.csv`、`run.log`。

## 异常处理速查

| 情况 | 行为 / 建议 |
|---|---|
| 空表或样本量 < 2/4 | `inventory` 输出 0 行；`compare_groups`/`compare_paired`/分类聚类抛 `ValueError` 并指明最低样本量；在 `notes` 记录并考虑 `status="partial"` |
| 列缺失 | 报错列出缺失列与可用列；先用 `check_schema` 或 `rename_columns` 对齐 |
| 类型不符/数值文本 | `inventory` 的 `likely_numeric_text` 标记；`coerce_numeric` 仅转 ≥90% 数值样列并记录转 NaN 数 |
| 哨兵值 | `detect_sentinels` 命中后人工确认，再 `replace_values(..., {-999: np.nan})` |
| 编码/分隔符 | 自动按 utf-8-sig→utf-8→gbk→cp1252→latin-1 探测；分隔符用 csv 解析（引号内逗号不误判） |
| 畸形 CSV | 自动重试 `on_bad_lines="skip"`；仍失败则抛可读错误，提示检查分隔符/编码/坏行 |
| Excel 缺引擎 | 明确提示安装 `xlrd>=2.0.1`（.xls）或 `openpyxl`，或转 CSV |
| SQLite 连接/权限失败 | `read_table`/`sqlite_schema` 抛 `RuntimeError` 并保留原始错误信息；只读库用只读方式读取 |
| 除零/零方差 | 相关/检验/标准化返回 `None/NaN→null` 或跳过，不伪造数字；在 `uncertainty` 说明 |
| 契约未解析到 | `check_result_coverage` 返回 `contract_defined=False, complete=False`；人工补字段并写入 `notes` |

## 自检、依赖与预算

- 自检：`python scripts/datasteps.py --selftest`（33 项：读取/账本/相关 CI/OLS 诊断/配对/列联表/合并/schema/分类/聚类/SQLite 读取与只读查询/契约解析/日志/绘图/相对路径等）。
- 依赖：`requirements.txt`（numpy、pandas、scipy、matplotlib；Excel 另需 `xlrd`/`openpyxl`）。`dependency_versions()` 写入 `run.log`。
- 预算：运行预算 64 次模型请求 / 900 秒 / 16384 token 响应；先跑 `auto_analyze.py` 一步落盘探索性交付（典型 1–5 秒），再针对任务修订，减少反复读大文件与手写统计代码。

## 参考资源

| 文件 | 用途 |
|---|---|
| `scripts/datasteps.py` | 全部确定性原语 + `--selftest` |
| `scripts/run_case.py` | Phase 0/1 盘点、契约提取、inventory、run.log 头 |
| `scripts/auto_analyze.py` | 一键探索性分析：描述/分组/相关/OLS 诊断/分类 CV/聚类/图 + partial result.json + report.md + 契约唯一匹配回填 |
| `examples/run_example.py` + `examples/example_case/` | 合成案例的完整输入→result.json→report.md 示例 |
| `examples/minimal_example.py` | 最小 DataFrame 流程示例 |
| `examples/benchmark_demo.py` | 本地合成数据对比 naive pandas 与 Skill（非官方基线） |
| `references/methods.md` | 方法选择、前提校验、效应量、CI、模型评估说明 |
| `references/charts.md` | 图表选型、误差棒口径、底层数据导出 |
| `references/failures.md` | 失败模式与处置、边界条件 |
| `templates/report.md`、`templates/result_schema.json`、`templates/checklist.md` | 报告模板、结果字段样例、质量门清单 |
| `README.md`、`SUBMISSION.md`、`CHANGELOG.md`、`LICENSE`、`GITHUB_URL.txt` | 使用说明、提交说明、版本记录、许可与公开链接 |

## 版本

v1.3（2026-12）：新增一键探索性流水线 `auto_analyze.py`（多表、`.data/.dat/.json` 输入、空 sheet 跳过、数值类别码分类目标排除泄漏）、`sqlite_query`（只读 SQL 查询）、`describe_numeric`、`resolve_contract_fields`（安全同义词与唯一匹配）、OLS 增加 RMSE/MAE、自检扩至 33 项。历史记录见 `CHANGELOG.md`。

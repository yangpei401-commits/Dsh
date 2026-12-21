---
name: scientific-data-analysis
description: End-to-end skill for multistep scientific data analysis on tabular files (CSV/TSV/Excel/SQLite/JSON). Use when a task asks to inspect messy data, clean/merge tables with a documented ledger, run assumption-checked statistical tests, regression diagnostics, classification/clustering, generate evidence-linked figures/tables, and write a verified result.json/report.md against an output_contract. 中文触发词：科研数据分析、多步骤数据分析、数据清洗与合并、统计检验、回归诊断、分类/聚类、图表与证据链、result.json、output_contract、SQLite 查询、缺失/异常/重复记录处理、可复现报告。
---

# 科研多步骤数据分析 Skill（v1.4）

目标：在 64 次模型请求 / 900 秒预算内，把「读数据 → 盘点 → 清洗（有账本）→ 检验/建模（先查前提）→ 图-表-证据同源 → 契约化输出 → 自检」做成可复算的闭环。**主路径是 `run_case.py` + 确定性原语**；`auto_analyze.py` 是可选探索加速器，默认只写工作区，不覆盖最终 `result.json`。

## Quick Start

```bash
# 0) 环境自检（应全部 PASS）：49 项原语自检 + auto 冒烟测试
python /skills/weekly-skill/scripts/datasteps.py --selftest
python /skills/weekly-skill/scripts/auto_analyze.py --selftest

# 1) Phase 0/1：盘点 /input、哈希、读取 case.json/task.md、提取 output_contract
python /skills/weekly-skill/scripts/run_case.py --input /input --output /app/output --work /app/work
# 读 /app/work/00_inventory.md 与 /input/task.md，明确目标变量、行单位、清洗规则、契约字段

# 2)（可选）探索性加速：默认只写 /app/work/auto_*，不动 /app/output/result.json
python /skills/weekly-skill/scripts/auto_analyze.py --input /input --output /app/output --work /app/work
# 仅在确实要先落盘早期 partial 交付时加 --commit（写 output/result.json + report.md + figures/）
# 大表可用 --max-rows 20000（默认）或 --fast
```

决策：任务简单/表干净 → 直接主路径；表多/需要快速摸清结构 → 先跑可选 auto（读 `auto_report.md` 与 `quality_checks.contract.candidates_not_auto_filled`），再按任务重写清洗与最终结果。**不要把 `auto_analyze.py` 的探索性 `partial` 结果直接当最终答案**。

## 标准流程（Phase 0–6）

- **Phase 0 盘点**：`run_case.py` 计算文件 SHA256、列出表/sheet/列类型/缺失/唯一值/重复行/哨兵，解析 `output_contract`，输出 `00_inventory.md/json` 与 `result_skeleton.json`。
- **Phase 1 对齐**：核对字段名、类型、单位（`check_schema`/`convert_units`/`check_units`）、主键与多表覆盖（`duplicate_report`/`merge_with_report`）；拼接保留 source row id。
- **Phase 2 清洗账本**：所有修改走 `CleanLedger`（哨兵→NaN、去重、缺失、异常标记/缩尾、过滤、重命名）；每步记录 `op/reason/rows_before/rows_after/rows_removed/columns_affected`。先看 `missing_report`/`outlier_report`，优先 `flag_outliers` 标记而非静默删除。
- **Phase 3 分析与前提校验**：`compare_groups`（Shapiro/Levene 自动选 t/Welch/ANOVA/Kruskal + 事后检验，可 `correction="holm"/"bonferroni"/"fdr_bh"`）；`compare_paired`；`categorical_association`；`correlation`（r/p/95% CI/成对 n）；`ols`（系数、R²、RMSE/MAE、Shapiro/DW/Breusch-Pagan/VIF/条件数与文本提示）；分类（逻辑回归含 AUC/标准化系数，k-NN，留出与 CV）；`kmeans`/`elbow_curve`/`cluster_profile`/`pca_transform`；`encode_categorical`、`coerce_datetime`。
- **Phase 4 图与底层数据**：按结论意图选图（分布/箱线/散点+趋势线/相关热图/残差+QQ/混淆矩阵/ROC/肘部/PCA/时间序列）；每张图自动保存精确绘图数据 CSV，标题注明 n 与统计量。
- **Phase 5 输出与契约**：`write_result_json` 写 `case_id`、`status`（`success`/`partial`/`failed`）、`main_results`、`evidence`、`quality_checks`、`uncertainty`、`changes`、`notes`、`provenance`，再把 `output_contract` 字段作为关键字参数写入（值必须来自实际计算；缺失/无法计算写 `uncertainty`/`notes`，不得编造）。`build_provenance` 记录 SHA256/依赖版本/种子/命令；`check_result_coverage`、`validate_result_schema` 做核对。
- **Phase 6 报告与自检**：`render_report` 生成 10 节报告；`write_run_log`/`append_run_log` 记录命令/退出码/耗时/版本；最后跑 `templates/checklist.md`。

## 硬性规则

1. **不静默丢数据**：删除/填补/替换必须写入 `changes`（`ledger.log`），保留 `n_raw` 与 `n_used`。
2. **契约字段只填真实算出的值**：`resolve_contract_fields` 只做唯一匹配（支持 `r2→r_squared`、`pval→p_value` 等安全同义词）；可用 `scope="auto_summary"` 限制搜索；多候选/缺失要人工决定。
3. **auto 的自动回填是保守的**：`auto_analyze.py` 的 `auto_summary` 只含结构字段（`n_rows` 等）和方法限定指标（`logistic_test_accuracy`、`knn_cv_accuracy`…）；裸 `accuracy`/`macro_f1`/`p_value`/`test_method` 等不会自动回填，候选值列在 `quality_checks.contract.candidates_not_auto_filled`。OLS 只有在 `target_verified=true`（task.md 显式目标或唯一匹配）时才回填 `r_squared`/`rmse`。
4. **前提先于检验**：小样本/偏态/方差不齐/重复测量/多组比较（多重校正）要在报告中说明；相关不等于因果；分类报告留出与交叉验证两种口径并注明是哪一种。
5. **数据格式**：CSV/TSV/TXT/TAB/DATA/DAT/XLSX/XLS/SQLite/JSON/JSONL 直接读；`.parquet/.feather/.ods/.sav/.dta` 在安装 optional 引擎时可读（缺引擎抛明确错误）；多 sheet/多表 `read_table` 返回 `dict[str, DataFrame]`，单表返回 DataFrame，用 `first_table(data)` 取第一张非空表；SQLite 只读查询用 `sqlite_query`（拒绝写语句与带 `=` 的 PRAGMA），写操作不要用。
6. **依赖**：只用 numpy/pandas/scipy/matplotlib + 标准库 sqlite3；导入失败给出清晰提示。
7. **失败不装成功**：无表可分析时 `auto_analyze.py` 输出 `status="failed"` 并记录 `read_errors`/`skipped_unsupported`/`skipped_empty`；部分步骤失败写 `errors` 并继续其余步骤。

## 常用 API（`import datasteps as ds`）

| 类别 | 函数 |
|---|---|
| 输入/盘点 | `discover_inputs`, `read_table`, `first_table`, `profile_tables`, `inventory`, `detect_sentinels`, `describe_numeric`, `sqlite_schema`, `sqlite_query`, `load_case`, `output_contract_fields`, `contract_fields_from_text` |
| 校验/对齐 | `check_schema`, `merge_with_report`, `duplicate_report`, `missing_report`, `outlier_report`, `check_units`, `convert_units`, `coerce_datetime`, `encode_categorical` |
| 清洗 | `CleanLedger`（`replace_values`, `flag_outliers`, `winsorize`, `filter_rows`, `drop_duplicates`, `dropna`, `fillna`, `rename_columns`, `cast_columns`, `summary`, `log`） |
| 分析与检验 | `compare_groups`, `compare_paired`, `categorical_association`, `correlation`, `ols`, `train_test_evaluate_classifier`, `cross_validate_classifier`, `kmeans`, `elbow_curve`, `cluster_profile`, `pca_transform`, `classification_metrics` |
| 图 | `plot_distribution`, `plot_group_comparison`, `plot_scatter(show_trend=True)`, `plot_correlation_heatmap`, `plot_residual_diagnostics`, `plot_qq`, `plot_confusion_matrix`, `plot_elbow_curve`, `plot_time_series`, `plot_roc_curve`, `plot_pca` |
| 输出/报告 | `write_result_json`, `validate_result_schema`, `check_result_coverage`, `resolve_contract_fields`, `render_report`, `write_run_log`, `append_run_log`, `build_provenance`, `dependency_versions`, `file_sha256` |

## 异常与边界（速查）

| 情形 | 处理 |
|---|---|
| 编码/分隔符/坏行 | `read_table` 自动尝试多种编码、`csv.reader` 判分隔符；坏行警告后跳过，仍不可读抛明确错误 |
| 单表/多表返回不一致 | 单表返回 DataFrame，多表返回 dict；统一用 `first_table` 或遍历 |
| 空表/空 sheet、不支持格式 | 空表记 `skipped_empty`、不支持记 `skipped_unsupported`；若全部无表 → `status="failed"`；inventory 仍可见 |
| SQLite 写/PRAGMA 赋值 | `sqlite_query` 抛 `ValueError`；改库请直接用 sqlite3 并记录 |
| 数值文本/类型混淆 | `inventory` 给 `numeric_text_columns`；`cast_columns` + `check_schema` 校验 |
| 缺失/重复/异常 | `missing_report`/`duplicate_report`/`outlier_report` 先审计；删除、填补、标记/缩尾均写入账本，不静默处理 |
| 多组比较/中文字体 | 记录 `correction` 与校正后 p/q；CJK 字体自动回退，缺失时首次绘图警告 |

## 验证与参考

- `datasteps.py --selftest`：**49 项**；`auto_analyze.py --selftest`：三场景（work-only 默认/`--commit` 保守回填/不支持输入 failed）。
- `python examples/smoke_test.py`：无外部数据一键回归（含 `run_example.py` 6/6 契约与本地基准）；`run_example.py --output DIR` 合成完整案例；`benchmark_demo.py` 本地合成基准。
- 真实 UCI（Iris/Wine/Concrete）开发环境 26 项回归通过；数据未随包，可按 README 复跑。
- 参考：`references/{methods,charts,failures}.md`、`templates/{report.md,result_schema.json,checklist.md}`、`CHANGELOG.md`。
- 预算：64 请求 / 900 秒 / 16384 token；避免一次读取完整 `auto_analysis.json`（结果 JSON 已压缩，明细/矩阵在 work 目录）。

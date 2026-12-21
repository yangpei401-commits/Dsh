# 多步骤科研数据分析 Skill — 提交说明（v1.4）

## 好任务：解决什么真实问题，为什么值得做

科研人员交给 Agent 的往往不是一道干净编程题，而是一批原始表格加一句需求：“这份实验记录里缺失值和重复记录怎么处理，几个分组之间有没有差异，结果画成什么图，能不能给一份能进组会的说明”。真实形态是多步骤编排——导入、核对字段、清洗、做统计、出图、写报告，每一步依赖上一步的产物，任何一步口径走偏，后面的数字和图形都会失真。

现有 Agent 的典型失效：任务边界不清（不知道算哪张表、哪一列）、换同结构数据就跑不动、过程不可复核（只剩结论和截图）、关键证据缺失（清洗掉多少行、按什么规则筛的都说不清）、失败后无法定位只能重来。本题把这条高频、可检查的分析链做成可复跑、可核验、诚实标注不确定性的 Skill：**既给出结果，也保留计算依据**。

## 好作品：方案怎么用，关键流程、输入输出和适用条件

**方案**：`SKILL.md`（≤10 KB 主文档）+ 确定性原语 `scripts/datasteps.py` + 启动器 `scripts/run_case.py` + **可选**探索加速器 `scripts/auto_analyze.py` + 参考/模板/完整示例/本地基准/一键回归。主路径由 `run_case.py` 与确定性原语构成，`auto_analyze.py` 默认只写工作区（`--commit` 才写 output），用于 1–4 秒内先摸清结构与非破坏性清洗预览，避免把探索性结果直接当最终答案。

**关键流程**：
1. **Phase 0 盘点**：`run_case.py` 扫描 `/input`，计算 SHA256，读取 `case.json`/`task.md`，解析 `output_contract`（dict/list/包装对象/文本 bullet/JSON 块），输出 `00_inventory.md/json`、`result_skeleton.json` 与 `run.log` 头。
2. **Phase 1 对齐**：`read_table` 支持 CSV/TSV/TXT/TAB/DATA/DAT/XLSX/XLS/SQLite/JSON/JSONL 及可选 `.parquet/.feather/.ods/.sav/.dta`；单表返回 DataFrame、多表/多 sheet 返回 dict（`first_table` 取首表）；`duplicate_report`/`missing_report`/`outlier_report`/`check_schema`（严格 kind/min/max/allowed/unique/单位）/`convert_units`/`check_units`/`merge_with_report`/`sqlite_schema`/`sqlite_query`（只读、拒绝 PRAGMA 赋值、URL 编码路径）。
3. **Phase 2 清洗账本**：`CleanLedger` 记录每步 op/reason/行数变化/受影响列/被删行索引（保留原始索引）；`replace_values`/`coerce_numeric`/`drop_duplicates`/`dropna`/`fillna`/`flag_outliers`/`winsorize`/`filter_rows`/`rename_columns`；审计类原语不修改数据，只给规则建议。
4. **Phase 3 统计建模**：`compare_groups` 自动 Shapiro/Levene 选 t/Welch/Mann-Whitney/ANOVA/Kruskal，效应量、事后两两、Bonferroni/Holm/BH-FDR；`compare_paired`、`categorical_association`、`correlation`（r/p/95% CI/成对 n）、`ols`（系数/CI/R²/调整 R²/RMSE/MAE + Shapiro/DW/BP/VIF/条件数 + `interpretation` 文本）、`train_test_evaluate_classifier`/`cross_validate_classifier`（逻辑回归含 AUC/标准化系数、k-NN、分层留出/5 折 CV）、`kmeans`/`elbow_curve`/`cluster_profile`/`pca_transform`、`encode_categorical`、`coerce_datetime`。
5. **Phase 4 可视化**：分布/箱线/散点（可趋势线+Pearson 标注）/相关热图/残差诊断/Q-Q/混淆矩阵/ROC/肘部/PCA/时间序列；每张图自动落盘精确绘图数据 CSV（相关图 r/p/n CSV）；CJK 字体回退与缺失警告；相对路径可用。
6. **Phase 5 结果与契约**：`write_result_json` 严格 JSON（NaN/Inf→null）并做结构校验 `validate_result_schema`；固定块 + `output_contract` 字段；`build_provenance` 写输入 SHA256、依赖版本、随机种子、命令；`resolve_contract_fields` 支持作用域搜索与安全同义词，仅唯一匹配才回填；`check_result_coverage` 在契约未解析时返回 `complete=False`。
7. **Phase 6 报告与自检**：`render_report` 10 节模板回填；`write_run_log`/`append_run_log` 记录命令/退出码/耗时/输出/版本；`examples/smoke_test.py` 一键回归。

**输入输出**：输入 `case.json` + `task.md` + 数据文件；输出 `/app/output/` 下 `result.json`、`report.md`、图与底层 CSV、清洗账本/表、`run.log`；`/app/work` 保存 inventory、完整自动分析 JSON、聚类标签等。

**适用条件**：通用科研表格数据的审计、清洗、统计、回归/分类/聚类、可视化与报告；不适用于原始影像/信号处理、深度学习、复杂抽样、混合效应/纵向/生存模型与涉密不可落盘数据（须在局限性与不确定性中说明）。

## 好效果：有无对比，效果如何

**验证结果（本地自验，非平台正式评分）**：
- 自检：`datasteps.py --selftest` **49/49 PASS**（v1.3 为 33 项，新增重复/缺失/异常报告、日期、哑变量、单位、严格 schema、BH-FDR、作用域契约匹配、AUC/系数、聚类画像/PCA、新图、schema 校验、provenance、PRAGMA 守卫、嵌套 JSON）；`auto_analyze.py --selftest` **3/3 PASS**；`examples/smoke_test.py` 全部 PASS；真实数据端到端回归（`tools/e2e_v12.py`，不随提交包）**26/26 PASS**。
- 一键探索（v1.4，`--commit`）：Concrete `.xls` **1.50 s / 6 图 / 55 KB**，从 task.md 短语 “regression of strength on…” 识别目标 `Concrete compressive strength`，自动匹配 `r2=0.6155`、`rmse=10.354`，`n_used` 缺失如实保留；Iris `.data` **1.11 s / 8 图 / 51 KB**，因契约是裸 `accuracy`/`macro_f1` 而**不自动回填**，在 `candidates_not_auto_filled` 列出留出与 CV 两种口径；混合目录（Concrete `.xls` 多 sheet + Iris SQLite + Wine `.data`）**3.85 s / 3 表 / 20 图 / 139 KB**（v1.3：33 图 / 224 KB）；Wine 数值类别码识别为分类目标且排除特征泄漏（k-NN CV=0.961）。
- Iris（150 行）：无表头正确识别；k-NN 5 折 CV accuracy=**0.960**，逻辑回归留出 **1.000**（AUC 字段已支持），KMeans k=3 silhouette=**0.462**；`petal_length` 三组 Shapiro p=0.055/0.158/0.110 但 Levene p<0.001 → Kruskal-Wallis p=**4.8e-29**、ε²=**0.875**，组均值 1.464/4.260/5.552。
- Wine（178 行）：k-NN CV **0.961**，KMeans silhouette=**0.285**；ANOVA p=3.3e-36、η²=0.607。
- Concrete（1030 行）：OLS R²=**0.6155**、adjusted R²=0.6125、RMSE=10.354；Durbin-Watson=1.281、Breusch-Pagan p<0.001、max VIF=7.49，诊断文本给出异方差/共线性提示。
- 示例案例（合成）：`examples/run_example.py` 28 行 → 账本 4 步清洗 → 25 行入组，Student t p=2.1e-19，`output_contract` 6/6 字段覆盖（complete=True），输出 `result.json`、`report.md`、图 + 底层 CSV、`00_inventory.md`；`provenance` 为 1.4.0。

**有无对比（本地合成基准，`examples/benchmark_demo.py`，非官方基线）**：在注入 -999 哨兵、重复行与异常值的合成数据上，naive pandas 把 -999 当数值，B−A 差值误差 **40.45**，前提检查 0 项，证据项 1 项，契约字段 2/5；使用本 Skill 的账本与检验后误差 **0.0086**，前提检查 2 项，证据项 5 项，契约字段 5/5，并生成图、底层 CSV 与 run.log。平台会以固定三案例对比基础 Agent 与加载本 Skill 的 Agent（3 次重复）；本提交不预置答案，`examples/benchmark_result.json` 仅为上述本地合成基准的可复跑结果。

**可靠体验**：默认 work-only 的 auto 不会覆盖最终结果；不支持格式/空表/坏行/缺引擎/全部无表时不再静默产出空 partial（`status=failed` + `skipped_unsupported`/`skipped_empty`/`read_errors`）；SQLite 只读 URI 对路径做 URL 编码并拒绝 `PRAGMA ...=...`；图数量与结果体积已压缩；相对路径、单表/多表接口、原始索引、编码顺序、坏行解析均已加固；失败或部分完成如实 `partial/failed` 并写边界。

**创新与生态**：账本式清洗与原始索引保持；非破坏性清洗预览 + `proposed_changes`；task.md 目标短语识别与 `target_verified` 门控；方法限定契约回填（裸 accuracy/p_value 不臆造）；作用域匹配；表内 BH-FDR；图-数-证据同源 CSV；49 项自检 + auto 三场景 + smoke test + 完整合成案例 + 可复跑基准 + README/SKILL/CHANGELOG/LICENSE/requirements/检查表，可直接部署复跑。

> 说明：正式三案例由平台在固定案例上运行并生成对照；本提交不包含正式案例数据或预制答案。GitHub 公开链接见 `GITHUB_URL.txt`。

# 多步骤科研数据分析 Skill — 提交说明（v1.3）

## 好任务：解决什么真实问题，为什么值得做

科研人员交给 Agent 的往往不是一道干净编程题，而是一批原始表格加一句需求：“这份实验记录里缺失值和重复记录怎么处理，几个分组之间有没有差异，结果画成什么图，能不能给一份能进组会的说明”。真实形态是多步骤编排——导入、核对字段、清洗、做统计、出图、写报告，每一步依赖上一步的产物，任何一步口径走偏，后面的数字和图形都会失真。

现有 Agent 的典型失效：任务边界不清（不知道算哪张表、哪一列）、换同结构数据就跑不动、过程不可复核（只剩结论和截图）、关键证据缺失（清洗掉多少行、按什么规则筛的都说不清）、失败后无法定位只能重来。本题把这条高频、可检查的分析链做成可复跑、可核验、诚实标注不确定性的 Skill：**既给出结果，也保留计算依据**。

## 好作品：方案怎么用，关键流程、输入输出和适用条件

**方案**：`SKILL.md` + 确定性原语 `scripts/datasteps.py` + 启动器 `scripts/run_case.py` + 一键探索流水线 `scripts/auto_analyze.py` + 参考/模板/完整示例/本地基准。七阶段流程带质量门，把最容易算错或说不清的环节固化为可审计函数；`auto_analyze.py` 可在 1–5 秒内先落盘一份诚实的 `partial` 交付（inventory、描述统计、分组比较、相关、OLS 诊断、分类 CV、聚类、图与底层 CSV、契约唯一匹配回填），再由 Agent 按任务精确修订，避免预算内从零开始。

**关键流程**：
1. **Phase 0 盘点**：`run_case.py` 扫描 `/input`，计算文件 SHA256，读取 `case.json`/`task.md`，提取 `output_contract`（支持 dict/list/包装对象/文本 bullet 或 JSON 块），输出 `00_inventory.md/json`；`auto_analyze.py` 可一键完成 Phase 0–5 探索性版本并标记 `status=partial`，只在契约字段值唯一存在时回填（`resolve_contract_fields`，支持 r2→r_squared 等安全同义词），多候选/缺失字段留待人工核对。
2. **Phase 1 导入对齐**：`read_table` 支持 CSV/TSV/Excel/SQLite/JSON/JSONL 及 `.data/.dat/.tab`，自动检测编码/分隔符/表头，单表返回 DataFrame、多表/多 sheet 返回 dict（空 sheet 自动跳过但保留在 inventory）；`inventory`/`detect_sentinels`/`check_schema`/`merge_with_report`/`sqlite_schema`/`sqlite_query`（只读 SQL + meta 审计）覆盖字段类型、哨兵值、跨表主键与未匹配行。
3. **Phase 2 清洗账本**：`CleanLedger` 记录每步 op/reason/行数变化/受影响列/被删行索引（默认保留原始索引）；支持 `replace_values`、`coerce_numeric`（仅转 ≥90% 数值样列）、`drop_duplicates`、`dropna`、`flag_outliers`、`winsorize`、`drop_outliers`、`filter_rows`、`rename_columns`。
4. **Phase 3 统计建模**：`compare_groups` 自动 Shapiro/Levene 选 Student/Welch t、Mann-Whitney、ANOVA、Kruskal-Wallis，含效应量、事后两两（均值差/CI/Cohen's d 或 rank-biserial）与 Bonferroni/Holm 校正；`compare_paired`、`categorical_association`、`correlation`（r、p、95% CI、每对 n，支持 pairwise/listwise）、`ols`（系数/CI/R²/调整 R² + 残差 Shapiro、Durbin-Watson、Breusch-Pagan、VIF、条件数）、`train_test_evaluate_classifier`/`cross_validate_classifier`（k-NN/逻辑回归、分层划分/5 折 CV、混淆矩阵、P/R/F1）、`kmeans`/`elbow_curve`/`silhouette_score`。
5. **Phase 4 可视化**：箱线/误差棒/散点/相关热图/残差诊断/Q-Q/混淆矩阵/肘部曲线；绘图自动保存底层数据 `*_data.csv`（相关图另存 r/p/n CSV）；中文标签回退 CJK 字体；相对路径可用。
6. **Phase 5 报告与结果**：`write_result_json` 写严格 JSON（NaN/Inf→null），回填 `output_contract` 全字段与 `case_id`、固定块、`provenance`；`render_report` 用 10 节模板回填数字，缺占位符直接报错；`check_result_coverage` 在契约未解析到时返回 `complete=False`，不会误报 100%。
7. **Phase 6 封装自检**：`--selftest`（33 项）、`append_run_log` 记录命令/退出码/耗时/输出/版本；图、底层 CSV、账本、inventory、脚本齐备可复算。

**输入输出**：输入 `case.json` + `task.md` + 数据文件（CSV/TSV/Excel/SQLite）；输出 `/app/output/` 下 `result.json`、`report.md`、图与底层数据 CSV、清洗表/账本、`run.log`（工作区 `/app/work` 保存 inventory 与分析脚本）。

**适用条件**：通用科研表格数据的清洗、统计、建模、可视化与报告；不适用于原始影像/信号处理、深度学习、复杂抽样、混合效应/纵向模型与涉密不可落盘数据（须在局限性与不确定性中说明）。

## 好效果：有无对比，效果如何

**验证结果（本地自验，非平台正式评分）**：
- 自检：`python scripts/datasteps.py --selftest` **33/33 PASS**；真实数据端到端回归（`tools/e2e_v12.py`，不随提交包）**26/26 PASS**。
- 一键探索流水线：`auto_analyze.py` 在合成示例（0.9s）、Iris `.data`（1.35s）、混合目录（Concrete `.xls` 多 sheet + Iris SQLite + Wine `.data`，3 表 33 图，5.2s）上全部跑通；Iris 示例契约自动匹配 accuracy=1.0、macro_f1=1.0 并正确报告 n_used 缺失；Wine 数值类别码 1/2/3 自动识别为分类目标且分类特征排除目标列（k-NN CV=0.961）。
- Iris（150 行）：无表头正确识别；k-NN 5 折 CV accuracy=**0.960**，逻辑回归留出 accuracy=**1.000**，KMeans k=3 silhouette=**0.462**；`petal_length` 三组 Shapiro p=0.055/0.158/0.110 但 Levene p<0.001 → Kruskal-Wallis p=**4.8e-29**、ε²=**0.875**，组均值 1.464/4.260/5.552；petal–sepal Pearson r=0.8718。
- Wine（178 行）：k-NN 5 折 CV accuracy=**0.961**，逻辑回归留出 **1.000**，KMeans silhouette=**0.285**；ANOVA p=3.3e-36、η²=0.607。
- Concrete（1030 行，`.xls` 多 sheet 自动识别）：OLS R²=**0.6155**、adjusted R²=0.6125；残差诊断 Durbin-Watson=1.281、Breusch-Pagan p<0.001、max VIF=7.49、条件数已报告；残差/Q-Q 图与底层 CSV 生成成功。
- 示例案例（合成）：`examples/run_example.py` 完整跑通：28 行 → 账本 4 步清洗 → 25 行入组，Student t p=2.1e-19，`output_contract` 6/6 字段覆盖（complete=True），输出 `result.json`、`report.md`、图 + 底层 CSV、`00_inventory.md`。

**有无对比（本地合成基准，`examples/benchmark_demo.py`，非官方基线）**：在注入 -999 哨兵、重复行与 500 异常值的合成数据上，naive pandas 流程把 -999 当数值，B−A 差值误差 **40.45**，前提检查 0 项，证据项 1 项，契约字段 2/5；使用本 Skill 的账本与检验后误差 **0.0086**，前提检查 2 项，证据项 5 项，契约字段 5/5，并生成图、底层 CSV 与 run.log。平台会以固定三案例对比基础 Agent 与加载本 Skill 的 Agent（3 次重复）；本提交不预置答案，`examples/benchmark_result.json` 仅为上述本地合成基准的可复跑结果。

**可靠体验**：已修复相对路径绘图、单表/多表返回歧义、`filter_rows` 重置索引、编码顺序、坏行解析等；对空表/列缺失/类型不符/哨兵值/零方差/样本量不足/缺 Excel 引擎/数据库失败/契约解析失败均给出明确处置；失败或部分完成如实 `partial/failed` 并写边界。

**创新与生态**：账本式清洗与原始索引保持；前提驱动的检验/建模自动选择；图-数-证据同源 CSV 与契约闭环；一键探索流水线先落盘诚实 partial 交付、契约唯一匹配不臆造；33 项自检 + 完整合成案例 + 可复跑基准 + README/CHANGELOG/LICENSE/requirements/检查表，可直接部署复跑。

> 说明：正式三案例由平台在固定案例上运行并生成对照；本提交不包含正式案例数据或预制答案。GitHub 公开链接见 `GITHUB_URL.txt`。

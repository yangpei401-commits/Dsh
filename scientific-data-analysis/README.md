# scientific-data-analysis — 多步骤科研数据分析 Skill（v1.4）

把科研数据“导入 → 字段对齐 → 清洗 → 统计/建模 → 可视化 → 报告”编排成**可检查、可复算**的流水线。所有易错步骤由确定性原语完成：清洗有账本、统计先校验前提、图表带底层数据 CSV、`result.json` 回填 `output_contract` 字段并保留输入 SHA256、依赖版本与随机种子。

## 1. 用途与边界

**适用**：科研表格（CSV/TSV/Excel/SQLite/JSON/JSONL）的字段核对、单位/缺失/重复/异常审计与清洗、组间与配对比较、列联表、相关、回归诊断、分类（留出 + 交叉验证）、聚类/画像/PCA、时间序列图、可复算报告。

**不适用**：原始影像/信号处理、深度学习训练、复杂抽样权重、混合效应/纵向/生存模型（超出原语范围，须在 `uncertainty` 说明）；`.parquet/.feather/.ods/.sav/.dta` 需可选引擎（缺引擎会给出明确报错）。

## 2. 文件清单

| 文件 | 用途 |
|---|---|
| `SKILL.md` | Skill 本体（≤10 KB）：快速开始、硬规则、Phase 0–6、API 速查、异常表 |
| `scripts/datasteps.py` | 确定性原语 + `--selftest`（**49 项**） |
| `scripts/run_case.py` | Phase 0/1 启动器：文件哈希、case/task 读取、契约提取、表盘点、`00_inventory.md/json`、`result_skeleton.json`、`run.log` 头 |
| `scripts/auto_analyze.py` | **可选**探索加速器（默认只写 `work/auto_*`；`--commit` 才写 output partial 交付）；含 `--selftest`、`--max-rows`、`--fast` |
| `references/methods.md` | 方法选型、前提检验、效应量/CI、分类/聚类、单位与时间处理 |
| `references/charts.md` | 图表选型、误差口径、底层数据导出 |
| `references/failures.md` | 异常与失败处理、自救顺序 |
| `templates/report.md` | 报告模板（10 节，占位符缺失会报错） |
| `templates/result_schema.json` | `result.json` 字段样例（`provenance` 1.4、契约覆盖） |
| `templates/checklist.md` | Gate 0–6 检查表（含审计/单位/清洗/契约/回归/分类/聚类/图 CSV） |
| `examples/example_case/` | 合成示例案例（`case.json`、`task.md`、`data.csv`，含哨兵/重复/异常） |
| `examples/run_example.py` | 完整端到端示例（支持 `--output DIR` 或位置参数） |
| `examples/minimal_example.py` | 最小 DataFrame 流程示例（合成数据） |
| `examples/smoke_test.py` | **一键回归**：selftest + auto selftest + run_example + benchmark（无需外部数据） |
| `examples/benchmark_demo.py` + `benchmark_result.json` | 本地合成 naive vs Skill 基准（非官方对照，可复跑） |
| `requirements.txt`、`LICENSE`、`CHANGELOG.md`、`GITHUB_URL.txt` | 依赖、许可、版本记录、公开链接 |

## 3. 环境依赖与版本

- Python 3.10+，标准库 `sqlite3`。
- 科学栈：`numpy`、`pandas`、`scipy`、`matplotlib`（评测环境 scientific-python 已预装）。
- 可选：`.xls` 需 `xlrd>=2.0.1`；`.xlsx` 需 `openpyxl`；`.parquet/.feather` 需 `pyarrow`；`.ods` 需 `odfpy`；`.sav` 需 `pyreadstat`；`.dta` 用 pandas 内置（缺失引擎均给明确报错并建议转 CSV）。
- 本地验证版本：Python 3.12.14 / numpy 2.5.3 / pandas 3.0.6 / scipy 1.15.1 / matplotlib 3.11.2。

## 4. 调用方式（Agent 视角）

```bash
# 0) 自检：49 项原语 + auto 三场景冒烟
python /skills/weekly-skill/scripts/datasteps.py --selftest
python /skills/weekly-skill/scripts/auto_analyze.py --selftest

# 1) 盘点输入并生成 inventory/契约清单
python /skills/weekly-skill/scripts/run_case.py --input /input --output /app/output --work /app/work

# 1b)（可选）探索性加速：默认只写 work/auto_*，不覆盖 output/result.json
python /skills/weekly-skill/scripts/auto_analyze.py --input /input --output /app/output --work /app/work
# 仅在要先落盘 partial 交付时显式 --commit（写 output/result.json + report.md + figures/）

# 2) 一键回归 / 完整示例 / 本地基准
python /skills/weekly-skill/examples/smoke_test.py
python /skills/weekly-skill/examples/run_example.py --output /tmp/example_output
python /skills/weekly-skill/examples/benchmark_demo.py --output /tmp/benchmark_output
```

Python 原语（路径按实际安装位置调整）：

```python
import sys; sys.path.insert(0, "/skills/weekly-skill/scripts")
import datasteps as ds

case = ds.load_case("/input/case.json")          # case_id, required_fields, contract_source
df, meta = ds.read_table("/input/data.csv")      # 单表→DataFrame；多表/多 sheet→dict
inv = ds.inventory(df)
print(ds.detect_sentinels(df))                   # -999/-99/999/0 哨兵候选
print(ds.duplicate_report(df, subset=["id"]))    # 重复组/冲突列/示例
print(ds.missing_report(df))                     # 逐列/模式/分组缺失
print(ds.outlier_report(df))                     # 各数值列 IQR 异常计数
sch = ds.check_schema(df, {"y": {"kind": "numeric", "min": 0, "max": 200}},
                      units={"x": "cm"}, actual_units={"x": "mm"})
df2, um = ds.convert_units(df, "x", "m", "cm")
df3, dm = ds.coerce_datetime(df, ["date"])

led = ds.CleanLedger(df)                         # 每步记录规则、行数、被删索引
led.replace_values("y", {-999: float("nan")}, reason="sentinel -999")
led.drop_duplicates(subset=["id"], keep="first", reason="dedup")
led.dropna(subset=["y"], reason="drop missing")
led.flag_outliers("y", method="iqr", k=1.5)      # 仅标记；也可 winsorize / filter_rows
clean = led.df

res = ds.compare_groups(clean, "group", "y", correction="fdr_bh")
paired = ds.compare_paired(clean, "before", "after")
corr = ds.correlation(clean, ["x1", "x2"])        # r, p, 95% CI, 每对 n
reg = ds.ols(clean, "y", ["x1", "x2"])            # 系数/CI/R²/RMSE/诊断/interpretation
clf = ds.train_test_evaluate_classifier(clean, "label", ["x1", "x2"], method="logistic")
cv = ds.cross_validate_classifier(clean, "label", ["x1", "x2"], method="knn", folds=5)
clu = ds.kmeans(clean, ["x1", "x2"], n_clusters=3, random_state=42)
prof = ds.cluster_profile(clean, clu["labels"], ["x1", "x2"])
enc, mapping = ds.encode_categorical(clean, ["group"])

fig = ds.plot_scatter(clean, "x1", "y", "/app/output/figures/scatter.png")  # 趋势线+底层 CSV
roc = ds.plot_roc_curve(y_true, y_score, "/app/output/figures/roc.png")
result = ds.write_result_json("/app/output/result.json", case_id=case["case_id"],
                              status="success", main_results={"compare": res},
                              evidence={"files_used": ["data.csv"]},
                              quality_checks={}, uncertainty={}, changes=led.log, notes={},
                              provenance=ds.build_provenance(["data.csv"], seeds=[42]), **contract_fields)
print(ds.check_result_coverage(result, case))
```

## 5. 自验结果（v1.4，本机运行，非平台正式分数）

- `scripts/datasteps.py --selftest`：**49/49 PASS**（新增：重复/缺失/异常报告、日期、哑变量、单位换算、严格 schema、BH-FDR、作用域契约匹配、AUC/标准化系数、聚类画像/PCA、新图、schema 校验、provenance、PRAGMA 守卫、嵌套 JSON）。
- `scripts/auto_analyze.py --selftest`：**3/3 PASS**（work-only 默认；`--commit` 契约保守回填；不支持输入 `failed`）。
- `examples/smoke_test.py`：全部 PASS（含 `run_example.py` 契约 6/6 complete=True）。
- 真实 UCI 回归（`tools/e2e_v12.py`，不随提交包）：**26/26 PASS**。
- `auto_analyze.py`（v1.4，`--commit`）：Concrete `.xls` 1.50 s / 6 图 / 结果 55 KB，task.md 短语识别目标 `Concrete compressive strength`，自动匹配 `r2=0.6155`、`rmse=10.354`，`n_used` 如实缺失；Iris `.data` 1.11 s / 8 图 / 51 KB，因契约是裸 `accuracy`/`macro_f1` 而**不自动回填**，在 `candidates_not_auto_filled` 列出留出与 CV 候选；混合目录（Concrete + Iris SQLite + Wine `.data`）3.85 s / 3 表 / 20 图 / 139 KB（v1.3 为 33 图 / 224 KB）；Wine 数值类别码识别为分类目标（k-NN CV=0.961）。
- **UCI 同源结果**：Iris k-NN CV 0.960、逻辑回归留出 1.000、KMeans k=3 silhouette=0.462；Wine k-NN CV 0.961、KMeans silhouette=0.285、ANOVA p=3.3e-36；Concrete OLS R²=0.6155、adjusted R²=0.6125、Durbin-Watson=1.281、Breusch-Pagan p<0.001、max VIF=7.49。
- 本地基准（合成数据，非官方对照）：naive pandas 把哨兵 -999 当数值，差值误差 40.45；Skill 账本后误差 0.0086；契约字段 2→5、前提检查 0→2、证据项 1→5。

> 自验使用 UCI Machine Learning Repository 的 Iris、Wine、Concrete Compressive Strength 公开数据；正式三案例由平台提供，本提交不包含正式数据或预制答案。

## 6. 评分维度 → 产物对照

| 维度 | 对应产物/机制 |
|---|---|
| 实际效果：任务完成度/正确性/完整性/可核验性 | Phase 0–6 质量门；`run_case.py` 盘点/契约清单；重复/缺失/异常/哨兵/单位/类型审计；前提驱动的检验/建模；图-数同源 CSV；`result.json` 契约覆盖 + `provenance`（输入 SHA256、依赖版本、种子、命令）+ `run.log` 捕获输出 |
| 使用增益：质量/效率/可验证性 | `smoke_test.py` 一键回归；确定性原语替代手写统计；可选 `auto_analyze.py` 默认工作区隔离、保守回填、压缩结果（混合 3 表 139 KB vs 224 KB，图 20 vs 33）；本地可复跑基准 |
| 创新增益 | 账本式清洗与原始索引保持；非破坏性清洗预览 + proposed_changes；task.md 目标短语识别与 `target_verified`；方法限定契约回填（裸 accuracy 不强填）；作用域匹配；BH-FDR 表内校正；PCA/画像/AUC/单位换算；图-数同源 |
| 可靠体验 | 49 项自检 + auto 三场景 + smoke test；不支持格式/空表/坏行/缺引擎/全失败 `status=failed` 等明确提示；README/SKILL/CHANGELOG 同步 v1.4；SKILL 精简至 9.6 KB |
| 生态贡献 | README/SKILL/CHANGELOG/LICENSE/requirements/检查表/模板/参考/合成案例/一键脚本；可选扩展引擎说明；本地基准可复跑 |
| GitHub 公开链接 | `GITHUB_URL.txt` 指向公开仓库目录，匿名可访问 |

## 7. 完成标准与自查

- `python scripts/datasteps.py --selftest` 全部 PASS（49 项）+ `auto_analyze.py --selftest` 3/3 + `examples/smoke_test.py` PASS。
- 对照 `templates/checklist.md` 逐项打勾；`check_result_coverage(...).complete == True`（契约解析不到时标 False，须人工核对）；`validate_result_schema` 通过。
- 报告数字由 `render_report` 回填；`write_result_json` 输出严格 JSON（NaN/Inf→null）；图中标注 n 与误差口径，并保留 `*_data.csv`。
- 抽查 1 个数字能从 `result.json` → 图底层 CSV → 账本步骤 → 原始行索引回溯。

## 8. 限制与失败处理

见 `references/failures.md`。核心：识别→记录→尝试替代→诚实降级。已知限制：不含混合效应/纵向/生存分析/深度学习；不提供加权抽样；SQLite 只读查询；`auto_analyze.py` 是探索性起步工具（不做清洗修改，通用 `accuracy`/`p_value` 等需按任务定义人工填写）；无 CJK 字体时中文图标签会回退并提示；Spearman 相关 CI 为基于 n 的近似；`.parquet/.ods/.sav` 等需可选引擎；超宽表/超大表可用 `--max-rows`/`--fast` 或手动抽样。部分完成一律 `status="partial"` 并写明边界。

## 9. 维护信息

- 版本：**1.4.0**（2026-12-21）。变更见 `CHANGELOG.md`：减法重构（SKILL 9.6 KB，auto 默认 work-only/`--commit`、压缩输出与图量、目标短语匹配与保守契约）；新增审计/单位/时间/哑变量/ROC/PCA/聚类画像/BH-FDR/可选格式/嵌套 JSON/schema 校验/provenance/auto selftest/smoke test；修复 SQLite URI 编码与 PRAGMA 赋值、裸 accuracy 误填、未支持格式静默空结果等。
- 来源：本提交目录；脚本仅依赖声明的标准库与科学栈，无个人文件或凭证依赖。
- 复算：按 `run.log` 命令在相同依赖版本下重跑；示例/基准为合成数据并已标注。

## 10. 许可

MIT License（见 `LICENSE`）。

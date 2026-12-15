# 分析检查清单（各阶段质量门）

把本清单复制到 `/app/work/checklist.md`，逐条打勾并写明证据位置。任何一项未通过，停下修正再进入下一阶段。

## 环境
- [ ] `python scripts/datasteps.py --selftest` 全部 PASS（33 项）
- [ ] `python -c "import numpy,pandas,scipy,matplotlib"` 无 ImportError
- [ ] 已记录依赖版本（`write_run_log` / `dependency_versions()`）

## Gate 0 — 任务与盘点
- [ ] 已读 `/input/task.md` 与 `/input/case.json`（或运行 `run_case.py` / `auto_analyze.py` 生成 `00_inventory.md`）
- [ ] 已列出 output_contract 全部字段（`load_case` / `output_contract_fields`；解析不到时人工从 task.md 提取）
- [ ] 已尝试 `auto_analyze.py` 的先期探索性交付，并核对其中 `status=partial` 与探索性假设（目标变量、未校正比较、未清洗）
- [ ] 已盘点输入文件：路径、格式、编码、表/工作表、SHA256（`discover_inputs`）
- [ ] 字段字典已写（原始名→规范名→类型→单位→来源）
- [ ] 数据与标签/字典不符之处已记录

## Gate 1 — 导入与对齐
- [ ] `read_table` 读入成功并记录 meta（编码/分隔符/表头/shape/warnings）；单表返回 DataFrame，多表用 `first_table`
- [ ] `inventory` 已跑：缺失、唯一值、重复行、缺失列汇总、疑似数值文本列
- [ ] `detect_sentinels` 已跑并核对 -999/-99/0 等哨兵值是否表示缺失
- [ ] `check_schema` 已对照数据字典核对缺列/多列/类型
- [ ] 字段映射表已写（`CleanLedger.rename_columns`）
- [ ] 跨表主键/重复键/未匹配键已核对（`merge_with_report`、`sqlite_schema`）

## Gate 2 — 清洗
- [ ] 重复记录：定义重复键、保留规则、删了几行（`CleanLedger` 已记录 removed_row_indices，索引保持原始行号）
- [ ] 哨兵缺失/类型纠正：转换失败的行已记录（`replace_values` / `coerce_numeric`）
- [ ] 缺失值：填补或删除规则 + 影响行数
- [ ] 异常值：判定方法与阈值 + 命中行；可删除、截尾（`winsorize`）或仅标记（`flag_outliers`）
- [ ] 清洗前后关键统计量对比（数值是否改变结论方向）
- [ ] 未静默丢数据：每条账本有 reason 与行数影响

## Gate 3 — 统计
- [ ] 方法选择依据已写
- [ ] 前提检验已跑：Shapiro（正态）、Levene（方差齐）、样本量、独立性
- [ ] 多组比较事后校正（Tukey/Bonferroni/Holm）已报告，含两两均值差/CI/效应量
- [ ] 配对设计用 `compare_paired`；分类×分类用 `categorical_association`
- [ ] 相关报告 r、p、95% CI 与每对 n（`correlation`）
- [ ] 回归报告 R²、系数 CI 与诊断（Durbin-Watson、Breusch-Pagan、VIF、残差 Q-Q）
- [ ] 分类/聚类：分层划分/交叉验证/混淆矩阵/F1；KMeans + 轮廓系数 + 肘部法
- [ ] 报告了效应量与 95% CI，不只 p 值
- [ ] 抽查 1 个数字能回溯到计算步骤与数据行

## Gate 4 — 可视化
- [ ] 图型与数据形态/结论意图匹配
- [ ] 坐标轴带单位，未截断掩盖差异
- [ ] 误差棒口径（SD/SE/95% CI）写明
- [ ] 样本量 n 标注在图上
- [ ] 图与统计数字同源一致
- [ ] 每张图已生成底层数据 CSV（自动 `*_data.csv`），并在报告/证据中列出
- [ ] 绘图代码已保留

## Gate 5 — 报告
- [ ] 正文数字由代码回填（`render_report`，无缺失占位符）
- [ ] 报告 = result.json = 表 = 图，逐项一致
- [ ] 含数据字典、清洗账本摘要、统计前提与结果、质量检查、异常说明、局限性、口径与版本

## Gate 6 — 封装与自检
- [ ] `result.json` 含 `case_id`、`status`、`main_results`、`evidence`、`quality_checks`、`uncertainty`、`changes`、`notes`（建议含 `provenance`）
- [ ] output_contract 全部字段已回填（`check_result_coverage` 的 `complete` 为 True；契约未解析到时会被标成 False，必须人工核对）
- [ ] `run.log` 含命令、退出码、耗时、捕获输出、依赖版本（`append_run_log`）
- [ ] 原始数据快照（SHA256）与分析脚本已保留
- [ ] 缺失/异常/失败查询/无法解释的结果分别写入 `notes`
- [ ] `status` 诚实（success / partial / failed）；partial 已写明边界

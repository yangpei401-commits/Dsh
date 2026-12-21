# 异常与失败处理清单（v1.4）

> 原则：**识别 → 记录 → 尝试替代 → 诚实降级**。绝不吞错、绝不编造数据补位。

## 1. 常见失败与处置

| 情况 | 识别方法 | 处置 |
|---|---|---|
| 空表 / 空文件 | 行数=0，或文件大小≈0 | 立即停止并报告“输入为空”，`status=failed`，写明路径与观察 |
| 列缺失 | 数据字典要求的字段在表中不存在 | `check_schema` 列出缺失/多列/类型不符；若可映射→`rename_columns` 并记录；否则 `partial/failed` |
| 类型不符 | 数值列读成字符串/文本、含 `#DIV/0!` 等 | `inventory` 标记 `likely_numeric_text`；`coerce_numeric` 只转 ≥90% 数值样列并记录转 NaN 数 |
| 哨兵缺失值 | 出现 -999/-99/999/0 等非自然值 | `detect_sentinels` 报告计数；人工确认后 `replace_values(col, {-999: np.nan})`，记录在账本 |
| 编码错误 | UnicodeDecodeError | 按 utf-8-sig → utf-8 → gbk → cp1252 → latin-1 顺序回退（单字节编码放最后），最终编码写入 meta |
| 分隔符/表头误判 | 列数异常、首行被当成数据 | `detect_delimiter`（csv 解析，引号内逗号不干扰）+ 表头嗅探；结果写进 meta 供复核 |
| 畸形 CSV / 坏行 | `ParserError`、列数不一致 | `read_table` 自动重试 `on_bad_lines="skip"`；仍失败抛可读错误（含分隔符/编码提示）；必要时手工传 `on_bad_lines` |
| 多表/多 sheet | SQLite 多表、Excel 多 sheet | `read_table` 返回 dict；单表/单 sheet 返回 DataFrame；用 `first_table(data)` 取首张非空表，并核对表名；空 sheet/空表在 `auto_analyze.py` 中跳过并记入 `skipped_empty`（仍列在 inventory） |
| SQL 查询 | 需要筛选/聚合/连接 | `sqlite_query(db, sql)` 只允许 SELECT/WITH/只读 PRAGMA/EXPLAIN，返回 `(df, meta)`（含 SQL 与行数）；写语句与 `PRAGMA ...=...` 赋值抛 `ValueError`；路径已 URL 编码（空格/`?`/`#` 安全） |
| 非标准表格扩展名 | `.data/.dat/.tab`、JSON/JSONL、可选 `.parquet/.feather/.ods/.sav/.dta` | `read_table` 支持 `.data/.dat/.tab` 与 `.json/.jsonl`（记录列表/列字典/嵌套 JSON 自动展开）；可选格式缺引擎时报错并提示安装；未知扩展名在 `auto_analyze.py` 记入 `skipped_unsupported` |
| 全部无表/空输入 | 只有不支持格式、空表或全部读取失败 | `auto_analyze.py` 输出 `status="failed"`（不再静默空 partial），`quality_checks` 列出 `skipped_unsupported`/`skipped_empty`/`read_errors`；不伪造结果 |
| 空组 / 样本量不足 | 组内 n<2、分类每类样本过少 | `compare_groups`/`compare_paired`/分类/聚类抛 `ValueError` 指明最低样本量；考虑 `status="partial"` 并说明 |
| 零方差 / 除零 | 标准差=0、CV/比率分母=0 | 守卫返回 None/0，不伪造数字；`uncertainty` 记录“检验未定义” |
| 数据库连接失败 / 权限不足 | sqlite 打开/查询异常、PermissionError | 记录原始错误；尝试只读打开一次；仍失败→`partial/failed` + 定位 |
| Excel 缺引擎 | ImportError（xlrd/openpyxl） | 明确提示安装 `xlrd>=2.0.1`（.xls）或 `openpyxl`，或先转 CSV |
| 依赖缺失 | ImportError | 用 `dependency_versions()` 检查；缺失时改用标准库/降级实现，或如实报告 |
| 契约解析不到 | `check_result_coverage` 返回 `contract_defined=False` | 不把空契约当 100% 覆盖；人工从 task.md 提取必需字段并逐项回填，写入 `notes` |
| 图表标签乱码 | 中文列名在无 CJK 字体环境显示方框 | 自动回退字体列表；仍乱码时报告中说明或改用英文标签 |
| 无法解释的结果 | 统计量与领域知识冲突、数值超出物理范围 | 标记“无法解释”，列出原始值与计算链，请求人工确认，不回改 |

## 2. 失败时的输出

- `status` 用 `partial`（部分完成）或 `failed`（未完成），**不要**用 `success` 冒充。
- `notes` 里逐条写：缺失、异常、失败查询、无法解释、人工确认项。
- `evidence` 里写清用了什么、失败在哪一步、如何复现；`provenance` 记录输入 SHA256 与行数。
- 部分结果必须列明“已完成字段/未完成字段/为什么没做/要补齐需要什么”。

## 3. 自救顺序（卡住时）

1. 缩小范围：先跑一个字段、一张表的最小闭环（`run_case.py` + `selftest`），确认管线通，再全量。
2. 换实现：一个函数失败，换等价实现（如 scipy 缺 → numpy 手写；Excel 读不了 → 先转 CSV；多表报错 → `first_table`）。
3. 保存现场：把已算出的中间结果、账本、日志先写入 `/app/output/`（`status="partial"` 也先落盘），再继续。
4. 仍卡住：诚实交付 `partial`，把定位写清楚。

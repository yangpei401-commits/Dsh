# 文献总结与结构化笔记（paper-structured-notes）

把一个真实科研论文转成**与章节对齐、字段齐备、锚点可回链、可继续复用**的结构化笔记，而不是一段压缩后的通读摘要。

## 1. 它解决什么问题

基础 Agent 读论文时常见四类失败：

1. **骨架漂移**：套用“背景—方法—结果—结论”通用模板，脱离论文自身章节与论证顺序；
2. **要素丢失**：漏掉让结论成立的前提条件、样本假设、统计口径；
3. **出处笼统**：只写“原文提到”，无法回到具体章节/段落/图表；
4. **不可复用**：输出是散文式摘要，无法检索、无法跨论文比较、无法继续加工。

本 Skill 用四条硬性标准反向约束（对得上 / 留得住 / 找得回 / 用得上），并给出可执行的工作流。

## 2. 目录结构

```
SKILL.md                        主技能：六步工作流 + 四条硬性标准
README.md                       本说明
references/
  field-schema.md               字段字典（论文卡片 / 知识点 / 摘要 / 状态枚举）
  anchor-format.md              锚点格式与校验规则
  self-check.md                 输出前自检清单
  exception-handling.md         扫描件/双栏/加密/超长文/非中文等处置
templates/
  notes.md                      人可读结构化笔记模板
  result.json                   result.json 骨架模板
scripts/
  extract_structure.py          从抽取文本识别章节骨架与段落/页码边界
examples/
  minimal-example.md            最小调用示例（示意，非正式案例答案）
```

## 3. 使用方法

### 触发

用户提供论文 PDF/DOI/文本并要求“文献总结 / 论文笔记 / 结构化笔记 / 读论文 / 整理文献 / paper notes / summarize paper”等即激活。Skill 通过 name/description YAML 前置元数据被 Agent 路由加载。

### 运行时（Harbor 契约）

- 输入：`/input/case.json`（含 `case_id`、`output_contract`）与 `/input/task.md`（任务要求），论文材料按题目给出。
- 工作目录：`/app/work`；输出到 `/app/output/`。
- 必交：`/app/output/result.json`，含 `output_contract` 全部字段 + `case_id` + `status`/`sources`/`uncertainty`/`change_log`。
- 人可读笔记：`/app/output/notes.md`。

### 六步工作流

| 步 | 动作 | 产物 |
|---|---|---|
| 0 | 读 case.json/task.md，识别文档形态 | 初始 result.json、策略选择 |
| 1 | 提取真实章节骨架 | `section_skeleton` |
| 2 | 逐章精读，四要素带锚点 | 逐章抽取结果 |
| 3 | 字段化整理 + 知识点归并 | `paper_card`、`knowledge_points`、`section_summaries` |
| 4 | 锚点校验 + 自检 | 修正 + `uncertainty` |
| 5 | 输出 result.json + notes.md | 最终产物 |

## 4. 关键方法

- **章节对齐**：先抽取论文自身标题层级生成骨架，摘要沿骨架展开；无标题才允许推断切分并显式标注。
- **字段化**：统一字段字典（见 `references/field-schema.md`），使同领域多篇论文可并排比较、程序化检索。
- **锚点回链**：统一锚点格式（见 `references/anchor-format.md`），硬事实精到段落/图表/公式，逐字核对 `quote`。
- **术语归一化**：缩写/全称/同义表述归并；矛盾条目保留双方并标 `conflict`，不擅自删除。
- **诚实状态**：区分 `confirmed`/`inferred`/`uncertain`/`not_reported`/`conflict`；区分机器可判定与必须人工确认字段。

## 5. 依赖

- 无第三方库强依赖；`scripts/extract_structure.py` 仅用 Python 3 标准库。
- 运行时工具由平台提供：pdf-text-tool（文字抽取）、pdf-render-tool + ocr-tool（扫描件）、latex-compiler / office-renderer（渲染预览）。

## 6. 适用范围与限制

- 适用：文字型或可 OCR 的论文 PDF、可读文本；中文与英文文献；总结、问答、提取、翻译、核验、知识结构化等任务。
- 限制：加密/权限受限文档只能如实报 `refused`，不绕过权限；图表公式缺失时只报缺失，不补造；结论性概括与局限判断仍需人工复核。

## 7. 异常处理与自检

- 异常处置见 `references/exception-handling.md`：同一策略失败两次即换策略，不盲目重试。
- 输出前跑 `references/self-check.md` 四问清单，未通过项改写为“未报告/无法判断/材料冲突”，不删除。

## 8. 维护

- 字段字典与模板保持向后兼容；新增字段需同步更新 `templates/result.json` 与 `notes.md`。
- 每次产出记录 `change_log`（步骤、改动、时间），便于复核与回滚。

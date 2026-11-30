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
QUICKSTART.md                   30秒上手指南
GITHUB_URL.txt                  GitHub 公开作品链接
references/
  field-schema.md               字段字典（论文卡片 / 知识点 / 摘要 / 状态枚举）
  anchor-format.md              锚点格式与校验规则（含三级校验算法）
  self-check.md                 输出前自检清单
  exception-handling.md         异常文档形态处置（含10种细化场景）
  discipline-templates.md       学科定制字段模板（CS/物理/化学/生物）
  innovation-boundary.md        与现有方案的创新边界对比
  extraction-patterns.md        抽取句法模式表（研究问题/方法/数据/结果/结论，含非标准变体）
  stability.md                  运行稳定性保障（幂等性/断点续传/缓存/增量更新）
templates/
  notes.md                      人可读结构化笔记模板
  result.json                   result.json 骨架模板
scripts/
  extract_structure.py          从抽取文本识别章节骨架与段落/页码边界
  verify_anchors.py             锚点三级校验工具（可独立运行）
  check_contract.py             契约字段、空值、case_id 与最终状态校验
  selftest.py                   离线自测（18 项合成用例，不依赖网络）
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

| 步 | 动作 | 产物 | 关键方法 |
|---|---|---|---|
| 0 | 读 case.json/task.md，识别文档形态 | 初始 result.json、策略选择 | 异常文档识别与处置 |
| 1 | 提取真实章节骨架 | `section_skeleton` | 标题层级提取，禁止套模板 |
| 2 | 逐章精读，四要素带锚点 | 逐章抽取结果 | **句法模式识别**（研究问题/方法/结果/结论） |
| 3 | 字段化整理 + 知识点归并 | `paper_card`、`knowledge_points`、`section_summaries` | **三级归并算法**（字面/别名/语义） |
| 4 | 锚点校验 + 自检 | 修正 + `uncertainty` | **三级校验**（存在性/一致性/语义相关性） |
| 5 | 输出 result.json + notes.md | 最终产物 | 字段契约 + 诚实状态 |

### 核心算法

- **字段抽取**：基于句法模式（"We propose..."、"Table X shows..."、"In conclusion..."）与语义角色识别研究问题、方法、结果、结论。
- **知识点归并**：三级算法——字面归并（精确匹配）、别名归并（词典匹配）、语义归并（编辑距离/词袋/向量相似度）。
- **锚点校验**：三级校验——存在性（格式/章节/页码/图表）、内容一致性（精确/模糊/数值匹配）、语义相关性（关键词覆盖+人工复核）。

## 4. 关键方法

- **章节对齐**：先抽取论文自身标题层级生成骨架，摘要沿骨架展开；无标题才允许推断切分并显式标注。
- **字段化**：统一字段字典（见 `references/field-schema.md`），使同领域多篇论文可并排比较、程序化检索。
- **锚点回链**：统一锚点格式（见 `references/anchor-format.md`），硬事实精到段落/图表/公式，逐字核对 `quote`。
- **术语归一化**：缩写/全称/同义表述归并；矛盾条目保留双方并标 `conflict`，不擅自删除。
- **诚实状态**：区分 `confirmed`/`inferred`/`uncertain`/`not_reported`/`conflict`；区分机器可判定与必须人工确认字段。
- **学科定制**：针对 CS/物理/化学/生物提供定制字段模板（见 `references/discipline-templates.md`），字段取并集，锚点格式统一。

## 5. 创新边界

与现有方案的对比见 `references/innovation-boundary.md`：

- **vs 通用摘要模板**：章节对齐 + 字段完备 + 锚点回链
- **vs 文献管理工具**：自动化字段抽取 + 结构化输出 + 锚点自动化
- **vs AI 阅读助手**：结构化笔记 + 可核验 + 可复用
- **vs 人工精读**：效率提升 + 一致性保障 + 规模化

核心创新点：章节对齐、字段完备、锚点回链、自动抽取、三级归并、三级校验、学科定制、诚实状态。

## 6. 依赖

- 无第三方库强依赖；`scripts/extract_structure.py` 仅用 Python 3 标准库。
- 运行时工具由平台提供：pdf-text-tool（文字抽取）、pdf-render-tool + ocr-tool（扫描件）、latex-compiler / office-renderer（渲染预览）。

## 7. 适用范围与限制

- 适用：文字型或可 OCR 的论文 PDF、可读文本；中文与英文文献；总结、问答、提取、翻译、核验、知识结构化等任务。
- 限制：加密/权限受限文档只能如实报 `refused`，不绕过权限；图表公式缺失时只报缺失，不补造；结论性概括与局限判断仍需人工复核。

## 8. 异常处理与自检

- 异常处置见 `references/exception-handling.md`：同一策略失败两次即换策略，不盲目重试。
- 输出前跑 `references/self-check.md` 四问清单，未通过项改写为“未报告/无法判断/材料冲突”，不删除。
- 自检报告示例见 `demo/self-check-report.md`（演示用，不随 Skill 提交）。

## 9. 快速开始

30秒上手见 `QUICKSTART.md`：
- 一句话使用：上传 PDF + “帮我读这篇论文，输出结构化笔记”
- 最小示例：输入/调用/输出完整演示
- 常用命令：抽取骨架、校验锚点、自检
- 常见问题：扫描件、超长文、英文论文、跨论文比较、矛盾处理

## 10. 维护

- 字段字典与模板保持向后兼容；新增字段需同步更新 `templates/result.json` 与 `notes.md`。
- 每次产出记录 `change_log`（步骤、改动、时间），便于复核与回滚。

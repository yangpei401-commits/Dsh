# 科研文献翻译 Skill — 使用与方法说明

## 1. 用途
把真实科研文献翻译为**可核验的双语对照结果**，重点解决基础 Agent 直译时的四类高频问题：
术语不一致、长文漏段/重段/错位、关系（否定/限定/因果/数字/公式/引用）失真、译文无法回原文核验。

## 2. 依赖与安装
- 入口：`SKILL.md`（YAML frontmatter：`name: literature-translation`）。
- 无第三方依赖；全部脚本仅用 Python 3 标准库。
- 解析 PDF 需系统命令 `pdftotext`（poppler-utils）；缺失时用 `--text` 传入已抽取文本。
- 平台运行时把 Skill 安装到 `/skills/weekly-skill/`，按 `SKILL.md` 流程执行。

## 3. 可执行管道（推荐，确定性步骤）

```bash
# 1) 抽取 + 分段：生成 work/segments.json（逐段源文 + 空译文槽）
python3 prepare_case.py --input-dir /input --work-dir /app/work

# 2) 术语锁定：填写 work/term_table.json（见 term_table_template.md）

# 3) 翻译：把每段译文写进 segments.json 的 translation/confidence/basis
#    （或写 work/translations.json：{para_id: {translation, confidence, basis}}）

# 4) 组装 + 自检：合成 result.json，并把自检报告写到 work/self_check.json
python3 assemble_result.py --work-dir /app/work --out /app/output/result.json

# 5) 独立复核（可单独复跑）
python3 verify_translation.py --source src.txt --target tgt.txt \
    --terms /app/work/term_table.json --segments /app/work/segments.json --out report.json
```

## 4. 输入输出
- 输入：`/input/case.json`（含 `case_id`，可含 `output_contract`）、`/input/task.md`、原文 PDF/文本。
- 中间：`/app/work/{case_meta,segments,term_table,translations,output_fields,changes}.json`。
- 输出：`/app/output/result.json`（逐段双语对照、术语表、分段清单、自检报告与量化指标、不确定项、证据定位）。

## 5. 关键方法
- **术语表锁定 + 全篇/分区回填**：唯一译名；译后扫描标题/摘要/正文/图注/结论统一漂移。
- **语义分段 + 跨页接续**：按空行段落边界切分，单换行不切段；跨页/跨栏/跨节合并并标注。
- **保护层遮蔽**：数字/单位/公式/文献编号用占位符遮蔽，译后原样回填。
- **关系校验**：否定、限定、因果让步三类关系计数对照，输出 `relation_score`。
- **量化自检**：术语一致率、段落完整率、数字/引用保持率、综合 `quality_score`，可独立复跑。

## 6. 适用场景与限制
- 适用：论文/综述/章节/摘要/图注/表格的 EN↔ZH 翻译，需术语统一与可回原文。
- 限制：不替代专业译审；公式/表格为图片、OCR 不可辨、原文残缺时，按 `exceptions.md` 显式标注，不臆造。

## 7. 失败处理
- 原文不可辨 → 标 `[原文不可辨]` + 页码。
- 术语冲突 → 登记多条目 + 语境条件。
- 材料冲突 → 两边保留 + 标注冲突位置。
- 部分完成 → 写清完成边界与未完成原因，不伪装完整。
- 自检 `fail` → 先修正再重跑，不带病输出。

## 8. 自查方法
跑 `assemble_result.py` 生成 `work/self_check.json`，再按 `verification_checklist.md` 逐项核对语义层；
`self_check_report.summary` 全部 `pass`（或已标注的 `warn`）且 `quality_score` 达阈值，才可判定 `success`。

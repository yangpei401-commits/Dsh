# 科研文献翻译 Skill — 使用与方法说明

## 1. 用途
把真实科研文献翻译为**可核验的双语对照结果**，重点解决基础 Agent 直译时的四类高频问题：
术语不一致、长文漏段/重段/错位、关系（否定/限定/因果/数字/公式/引用）失真、译文无法回原文核验。

## 2. 依赖与安装
- `SKILL.md` 为入口（YAML frontmatter：`name: literature-translation`）。
- 配套资源与 `SKILL.md` 同目录：`term_table_template.md`、`segmentation_rules.md`、`verification_checklist.md`、`output_schema.md`、`exceptions.md`、`verify_translation.py`、`EXAMPLE.md`。
- 无第三方依赖；校验脚本仅用 Python 3 标准库。
- 平台运行时将 Skill 安装到 `/skills/weekly-skill/`，按 `SKILL.md` 流程执行。

## 3. 调用步骤（一次完整翻译）
1. **读材料**：用 `pdf-text-tool`/`ocr-tool` 抽取原文，建立结构地图（Phase 0）。
2. **建术语表**：抽取领域术语并锁定（Phase 1）。
3. **语义分段**：按段落边界切分，合并跨页/跨栏/跨节段（Phase 2）。
4. **逐段翻译**：数字/单位/公式/引用先遮蔽，译后回填；校验关系（Phase 3）。
5. **自检回填**：跑 `verify_translation.py` + 人工清单，统一术语（Phase 4）。
6. **对齐输出**：逐段双语对照 + 源定位 + 置信度 + 译法依据（Phase 5）。
7. **写结果**：`/app/output/result.json`，含 `case_id`、状态、证据、不确定项（Phase 6）。

## 4. 输入输出
- 输入：待翻译文本（PDF/文本）；源/目标语言；可选术语表 JSON。
- 输出：`result.json`（逐段双语对照、术语表、分段清单、自检报告、不确定项、证据定位）。

## 5. 关键方法
- **术语表锁定 + 全篇回填**：术语唯一译名，翻译后统一漂移。
- **语义分段 + 跨页接续**：不按字数切，段号与原文一一对应。
- **保护层遮蔽**：数字/单位/公式/文献编号用占位符遮蔽，防改写。
- **关系校验**：否定、限定、因果让步、指代逐句核对。
- **确定性自检脚本**：`verify_translation.py` 输出 JSON 报告，可独立复跑。

## 6. 适用场景与限制
- 适用：论文/综述/章节/摘要/图注/表格的 EN↔ZH 翻译，需术语统一与可回原文。
- 限制：不替代专业译审；公式/表格为图片、OCR 不可辨、原文残缺时，按 `exceptions.md` 显式标注，不臆造。

## 7. 失败处理
- 原文不可辨 → 标 `[原文不可辨]` + 页码。
- 术语冲突 → 登记多条目 + 语境条件。
- 材料冲突 → 两边保留 + 标注冲突位置。
- 部分完成 → 写清完成边界与未完成原因，不伪装完整。

## 8. 自查方法
跑 `python3 verify_translation.py --source 原文.txt --target 译文.txt --terms terms.json`，
再按 `verification_checklist.md` 逐项核对；两者都通过才可判定 `success`。

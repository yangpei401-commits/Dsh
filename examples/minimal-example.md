# 最小调用示例（示例，非正式案例结果）

> 本文件是**示意示例**，用来说明调用方式与输出结构。输入论文为一段合成示例文本，输出为示意结果，**不代表任何正式测试案例的答案**。正式案例由平台提供，运行时读 `/input/case.json` 与 `/input/task.md`，按 SKILL.md 流程实际生成。

## 1. 输入

### `/input/case.json`（示意）

```json
{
  "case_id": "demo-reading-001",
  "task": "对该论文做章节对齐的文献总结，输出结构化笔记并保留原文锚点。",
  "output_contract": ["summary", "key_findings", "limitations", "anchors"]
}
```

### `/input/task.md`（示意）

```markdown
阅读随附论文 materials/demo.pdf，按论文自身章节顺序输出结构化笔记：
1) 章节对齐摘要；2) 主要发现与结论；3) 作者自述局限；
每条关键结论给出来源锚点（章节/段落/页码）。不得虚构未出现的内容。
```

### `materials/demo.pdf` 抽取文本（示意，节选）

```text
Abstract

We study the effect of parameter α on convergence.

1 Introduction

Solving large systems requires fast convergence.

1.1 Motivation

Existing methods fail when α > 1.

2 Method

We propose Algorithm A with learning rate 0.01 and α = 2.

3 Results

Figure 2 shows Algorithm A converges 3× faster.

3.1 Accuracy

Table 1 reports 98% accuracy.

4 Discussion

The gain holds only for α ∈ [0, 5].

Conclusion

Algorithm A outperforms the baseline under the stated range.
```

## 2. 调用方式

Agent 加载本 Skill 后，按六步工作流执行：

1. 读 `/input/case.json` 取 `case_id` 与 `output_contract`；
2. 读 `/input/task.md` 明确任务边界；
3. 抽取 PDF 文本，用 `scripts/extract_structure.py` 生成章节骨架；
4. 逐章抽取、字段化整理、锚点校验；
5. 写 `/app/output/result.json` 与 `/app/output/notes.md`。

## 3. 示意输出（节选）

### `/app/output/notes.md`（示意，标注为示例）

```markdown
# demo（合成示例论文）

- 运行状态：success

## 一、研究概览
- 研究问题：参数 α 对收敛速度的影响（§1 ¶1）
- 方法：Algorithm A，learning rate 0.01，α = 2（§2 ¶1）
- 主要发现：Algorithm A 收敛快 3×（图2，§3 ¶1）
- 结论：在所述范围内优于基线（§Conclusion ¶1）
- 局限：增益仅在 α ∈ [0, 5] 成立（§4 ¶1）

## 二、章节骨架
§1 Introduction（1.1 Motivation 承接 §1 的问题）
§2 Method → §3 Results（图2、表1）→ §4 Discussion → §Conclusion

## 三、知识点条目
| id | 类型 | 内容 | 锚点 | 状态 |
|----|------|------|------|------|
| kp-001 | variable | 学习率 = 0.01 | §2 ¶1 | confirmed |
| kp-002 | finding | 收敛快 3× | 图2 §3 ¶1 | confirmed |
| kp-003 | limitation | 仅 α∈[0,5] 成立 | §4 ¶1 | confirmed |
```

### `/app/output/result.json`（示意，标注为示例）

```json
{
  "case_id": "demo-reading-001",
  "status": "success",
  "summary": "合成示例论文的结构化摘要（按章节对齐）",
  "key_findings": ["Algorithm A 收敛快 3×（图2，§3 ¶1）"],
  "limitations": ["增益仅在 α ∈ [0,5] 成立（§4 ¶1）"],
  "anchors": ["§2 ¶1", "图2 §3 ¶1", "§4 ¶1"],
  "uncertainty": [],
  "change_log": [{"step": "init", "note": "完成读取与抽取", "time": ""}]
}
```

> 正式运行时，`result.json` 的字段必须与 `/input/case.json` 的 `output_contract` 完全一致，并追加 `status`、`sources`、`uncertainty`、`change_log`。

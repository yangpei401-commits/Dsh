# 快速开始（30秒上手）

## 一句话使用

> "帮我读这篇论文，输出结构化笔记" + 上传 PDF

Agent 自动执行六步工作流，产出 `result.json` + `notes.md`。

## 最小示例

### 输入

```bash
# 平台运行环境
/input/case.json       # 含 case_id、output_contract
/input/task.md         # 任务要求
/input/paper.pdf       # 论文原文

# 本地测试环境
paper.pdf              # 任意论文 PDF
```

### 调用

```python
# Agent 加载本 Skill 后，自动执行：
1. 读 case.json/task.md → 列出全部任务要求（可叠加，不单选）
2. 抽取 PDF 文本 → 识别章节骨架
3. 逐章抽取四要素 → 带锚点
4. 字段化整理 → 归并知识点
5. 锚点校验 → 自检
6. 输出 result.json + notes.md
```

### 输出

> 以下为**示例输出**（合成示例论文，非正式案例结果），仅说明输出结构。完整调用示例见 `examples/minimal-example.md`。

```json
{
  "case_id": "demo-reading-001",
  "status": "success",
  "paper_card": {
    "title": "合成示例论文",
    "research_question": "参数 α 对收敛速度的影响（§1 ¶1）",
    "methods": [
      {"name": "Algorithm A", "condition": "learning rate 0.01，α=2", "anchor": "§2 ¶1"}
    ],
    "key_findings": ["Algorithm A 收敛快 3×（图2，§3 ¶1）"]
  }
}
```

```markdown
# 合成示例论文

## 研究概览
- 研究问题：参数 α 对收敛速度的影响（§1 ¶1）
- 方法：Algorithm A，learning rate 0.01，α=2（§2 ¶1）
- 主要发现：Algorithm A 收敛快 3×（图2，§3 ¶1）
- 局限：增益仅在 α∈[0,5] 成立（§4 ¶1）

## 章节骨架
§1 Introduction → §2 Method → §3 Results → §4 Discussion → §Conclusion
```

## 常用命令

### 抽取章节骨架

```bash
python3 scripts/extract_structure.py paper.txt > skeleton.json
```

### 校验锚点

```bash
python3 scripts/verify_anchors.py result.json paper.txt
# 自动执行 Level 1（存在性）、Level 2（quote 一致性、数值子集）
# Level 3（语义相关性）给出关键词覆盖初筛，跨语言时自动转人工
```

### 自检

```bash
# 契约结构与最终状态检查
python3 scripts/check_contract.py /app/output/result.json /input/case.json

# 离线自测脚本（合成用例，不依赖网络）
python3 scripts/selftest.py

# 再按 references/self-check.md 的四问清单逐项核对
# 对得上 / 留得住 / 找得回 / 用得上
```

## 常见问题

### Q1: 论文是扫描件怎么办？

A: 自动识别为扫描件 → 用 `pdf-render-tool` 渲染 → `ocr-tool` 识别 → 锚点标注"OCR，供复查"。

### Q2: 论文很长（>50页）怎么办？

A: 自动分块，逐章处理，记录预算消耗，先落盘已完成章节。

### Q3: 论文是英文的，笔记用什么语言？

A: 跟随任务说明的语言；未指定时默认中文笔记。关键证据的 `quote` 始终保留原文原句，避免翻译引入数值或术语偏差。

### Q4: 如何跨论文比较？

A: 所有论文输出统一 `paper_card` schema，字段对齐，可直接并排比较：

| 字段 | 论文A | 论文B |
|---|---|---|
| research_question | ... | ... |
| methods | ... | ... |
| key_findings | ... | ... |

### Q5: 发现原文有矛盾怎么办？

A: 保留双方 + 标 `status="conflict"` + 在 `uncertainty` 说明，不擅自删除。

## 下一步

- 详细方法：读 `SKILL.md`
- 字段定义：读 `references/field-schema.md`
- 学科定制：读 `references/discipline-templates.md`
- 完整示例：读 `examples/minimal-example.md`

# 运行稳定性保障（Stability & Reliability）

本文件定义本 Skill 在**重复运行、中断恢复、缓存复用、增量更新**方面的保障机制，确保在不同论文类型、篇幅和重复运行下持续产出可用笔记。

## 1. 幂等性（Idempotency）

**定义**：同一论文多次运行，输出结果一致（除时间戳外）。

### 保障措施

1. **确定性抽取**：
   - 字段抽取基于**固定句法模式表**（SKILL.md 第2步），不依赖随机性。
   - 章节骨架抽取脚本 `scripts/extract_structure.py` 是确定性算法，同一输入必得同一输出。

2. **确定性归并**：
   - 三级归并算法按固定顺序执行（字面→别名→语义），不依赖运行顺序。
   - 相似度计算使用固定阈值（编辑距离≤3、Jaccard>0.7、余弦>0.85）。

3. **确定性校验**：
   - 三级校验算法是确定性规则（存在性/一致性/语义相关性），不依赖外部状态。

4. **时间戳隔离**：
   - `change_log` 中的时间戳单独记录，不影响核心字段（`paper_card`、`knowledge_points`）的一致性。

### 验证方法

```bash
# 同一论文运行两次，对比核心字段
diff <(jq '.paper_card' run1.json) <(jq '.paper_card' run2.json)
diff <(jq '.knowledge_points' run1.json) <(jq '.knowledge_points' run2.json)
# 应输出空（一致）
```

## 2. 断点续传（Checkpoint & Resume）

**定义**：处理中断后，从上次完成的位置继续，不重复已完成工作。

### 保障措施

1. **分步落盘**：
   - 每完成一步（第0-5步），立即更新 `/app/output/result.json`。
   - 每完成一章的抽取，立即追加到 `section_summaries[]` 与 `knowledge_points[]`。

2. **状态标记**：
   - `status` 字段：`in_progress`（进行中，过程占位）/ `partial` / `success` / `cannot_judge` / `refused`；最终提交不得停留在 `in_progress`，必须转为后四者之一。
   - `progress` 字段：`{current_step: 2, completed_sections: ["§1", "§2"], total_sections: 7}`。

3. **断点记录**：
   - 在 `change_log` 中记录每步完成时间与产出文件路径。
   - 在 `checkpoint.json` 中记录：已处理章节、已抽取条目数、当前预算消耗。

4. **恢复策略**：
   - 重启后先读 `checkpoint.json`，跳过已完成章节。
   - 从 `current_step` 继续执行，不重复已完成步骤。

### 示例 checkpoint.json

```json
{
  "case_id": "demo-001",
  "current_step": 3,
  "completed_steps": [0, 1, 2],
  "completed_sections": ["§Abstract", "§1", "§2", "§3"],
  "total_sections": 7,
  "knowledge_points_count": 15,
  "budget_used": {"model_requests": 12, "time_seconds": 180},
  "last_update": "2026-11-28T12:00:00Z"
}
```

## 3. 缓存机制（Caching）

**定义**：已抽取的章节、已校验的锚点、已归并的知识点不重复处理。

### 保障措施

1. **章节级缓存**：
   - 每章抽取结果缓存到 `/app/work/cache/sections/{section_id}.json`。
   - 重复运行时，先检查缓存，命中则直接读取。

2. **锚点校验缓存**：
   - 已校验的锚点结果缓存到 `/app/work/cache/anchors/{anchor_hash}.json`。
   - 相同锚点不重复校验。

3. **术语归并缓存**：
   - 领域术语表缓存到 `/app/work/cache/glossary.json`。
   - 跨论文复用同一领域的术语表。

4. **缓存失效**：
   - 论文内容变化（MD5 校验）→ 缓存失效，重新处理。
   - 字段字典/锚点格式更新 → 相关缓存失效。

### 缓存目录结构

```
/app/work/cache/
├── sections/
│   ├── §1.json
│   ├── §2.json
│   └── ...
├── anchors/
│   ├── a3f2b1.json
│   └── ...
└── glossary.json
```

## 4. 增量更新（Incremental Update）

**定义**：论文更新（如 arXiv 新版本）时，只处理变化部分，不重新处理全文。

### 保障措施

1. **版本检测**：
   - 记录论文版本号（如 arXiv v7）与 MD5。
   - 检测到新版本时，对比变化章节。

2. **变化定位**：
   - 对比新旧版本的章节骨架，识别新增/删除/修改的章节。
   - 对比段落级内容，定位变化段落。

3. **增量处理**：
   - 只重新抽取变化章节的四要素。
   - 只重新校验变化章节的锚点。
   - 未变化章节直接复用缓存。

4. **变更记录**：
   - 在 `change_log` 中记录：版本号变化、变化章节、新增/删除/修改的条目。

### 示例变更记录

```json
{
  "version_change": "v6 → v7",
  "changed_sections": ["§6.2"],
  "added_knowledge_points": ["kp-021"],
  "modified_knowledge_points": ["kp-007"],
  "deleted_knowledge_points": [],
  "unchanged_sections": ["§1", "§2", "§3", "§4", "§5"]
}
```

## 5. 异常恢复（Error Recovery）

**定义**：单步失败不导致整体失败，记录失败原因并继续可继续的部分。

### 保障措施

1. **步骤级容错**：
   - 第1步（骨架抽取）失败 → 尝试推断切分，标注 `extraction_basis=inferred`。
   - 第2步（字段抽取）某章失败 → 跳过该章，标注 `status="partial"`，继续下一章。
   - 第4步（锚点校验）某条失败 → 标注该条 `status="uncertain"`，继续校验其他条目。

2. **策略降级**：
   - 文字抽取失败 → 尝试 OCR。
   - OCR 失败 → 标注 `status="refused"`，写明原因。
   - 语义归并失败 → 退化为字面归并 + 别名归并。

3. **失败记录**：
   - 每步失败都记录到 `change_log`：失败步骤、失败原因、降级策略、可人工接管位置。

4. **部分产物**：
   - 即使失败，也保留已完成的章节与条目，`status="partial"`。
   - 明确标注缺口：哪些章节未完成、哪些字段未抽取。

### 示例部分产物

```json
{
  "status": "partial",
  "completed_sections": ["§Abstract", "§1", "§2"],
  "failed_sections": ["§3"],
  "failure_reason": "§3 图表公式缺失，无法抽取关键数值",
  "manual_takeover": "需人工阅读 §3 p.2-6，补充 Model Architecture 的超参数",
  "usable_output": "§Abstract/§1/§2 的结构化笔记已完整产出"
}
```

## 6. 预算管理（Budget Management）

**定义**：在有限预算（64 model requests, 900s）内，优先保证核心字段的完整性。

### 保障措施

1. **优先级排序**：
   - P0 字段（研究问题/方法/结果/前提条件）优先处理。
   - P1 字段（数据/结论/局限）其次。
   - P2 字段（术语表/图表索引）最后。

2. **预算监控**：
   - 每步记录预算消耗（model requests / time）。
   - 达到 80% 预算时，停止 P2 字段处理，优先保证 P0/P1 字段完整。

3. **提前落盘**：
   - 每完成一章就落盘，不等到最后。
   - 达到 90% 预算时，强制输出当前产物，`status="partial"`。

4. **预算不足时的降级**：
   - 跳过语义归并（Level 3），只做字面+别名归并。
   - 跳过语义相关性校验（Level 3），只做存在性+一致性校验。
   - 跳过长篇论文的次要章节（如附录），优先处理正文章节。

### 示例预算分配

```json
{
  "budget_total": {"model_requests": 64, "time_seconds": 900},
  "budget_allocated": {
    "step_0_input": {"requests": 2, "time": 30},
    "step_1_skeleton": {"requests": 3, "time": 60},
    "step_2_extract": {"requests": 30, "time": 400},
    "step_3_assemble": {"requests": 10, "time": 150},
    "step_4_validate": {"requests": 10, "time": 150},
    "step_5_output": {"requests": 2, "time": 30},
    "reserve": {"requests": 7, "time": 80}
  }
}
```

## 7. 稳定性测试清单

在提交前，对以下场景进行测试：

- [ ] **幂等性**：同一论文运行 3 次，核心字段一致。
- [ ] **断点续传**：处理到第3步时中断，重启后从第3步继续。
- [ ] **缓存复用**：第二次运行时，已处理章节直接从缓存读取。
- [ ] **增量更新**：论文 v6 → v7，只处理变化章节。
- [ ] **异常恢复**：第2步某章失败，跳过该章继续处理其他章节。
- [ ] **预算不足**：模拟预算达到 80%，验证是否优先保证 P0/P1 字段。
- [ ] **长篇论文**：50页论文，验证分块处理与预算管理。
- [ ] **扫描件**：OCR 识别，验证锚点标注与不确定性记录。
- [ ] **非中文论文**：英文论文，验证字段抽取与笔记语言。
- [ ] **中文编号论文**：`一、` / `第X章` / `（一）`，验证骨架识别与中文锚点。

## 8. 稳定性指标

| 指标 | 目标 | 验证方法 |
|---|---|---|
| 幂等性 | 100% | 同一论文 3 次运行，核心字段 diff 为空 |
| 断点续传成功率 | 100% | 中断后重启，从断点继续，无重复工作 |
| 缓存命中率 | >80%（第二次运行） | 统计缓存命中次数 / 总章节数 |
| 增量更新效率 | >90%（只处理变化章节） | 统计变化章节数 / 总章节数 |
| 异常恢复率 | 100% | 单步失败后，可继续处理其他步骤 |
| 预算达标率 | 100% | 预算达到 80% 时，P0/P1 字段完整 |
| 重复运行一致性 | 100% | 同一论文多次运行，输出一致 |

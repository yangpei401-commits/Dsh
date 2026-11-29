# 验证日志（Benchmark / Verification Log）

> 只记录**实际执行过**的验证。真实论文与合成样例严格区分；未运行的项目明确标注「未运行」，不给数字。所有数字均可用 `scripts/verify_anchors.py` 或 `demo/reproduce.sh` 复算。

## 1. 已执行验证

| # | 输入 | 类型 | 语言 | 章节体系 | 状态 |
|---|---|---|---|---|---|
| 1 | Attention Is All You Need（arXiv:1706.03762），15 页 | 真实论文 | 英 | 阿拉伯数字 `1 / 3.1 / 3.2.1` | ✅ 已运行 |
| 2 | Observation of Gravitational Waves…（arXiv:1602.03837），16 页 | 真实论文 | 英 | 罗马数字 `I. / II. / VIII.` | ✅ 已运行 |
| 3 | 中文样例（**合成文本，非真实论文**） | 合成样例 | 中 | `一、 / （一）`；另测 `第X章` | ✅ 合成回归 |
| 4 | mock-contract-001（**合成契约演练**） | 合成样例 | 英 | 阿拉伯数字 | ✅ 本地契约演练 |

## 2. 章节骨架抽取结果（`extract_structure.py`）

| 案例 | 抽取条目 | 真实/预期章节 | 误报 | 漏检 | 备注 |
|---|---|---|---|---|---|
| Attention | 25 | 23 | 2（`§3` 残页号合并、`§4.33` 表格 BLEU） | 0 | 误报均为表格/残页伪标题 |
| LIGO | 9 | 9（§I–§VIII + ACKNOWLEDGMENTS） | 0 | 0 | 修复罗马数字识别前误报 ~130 条 |
| 中文合成样例 | 11 | 11（摘要、一至五、二级（一）（二）、参考文献） | 0 | 0 | `第X章` 另一样例 4/4 正确 |
| 契约演练 mock | 8 | 8 | 0 | 0 | 结果回填至 `paper_card.section_skeleton` |

> LIGO 首次运行暴露「罗马数字章节未识别 + 页眉/作者单位误判」缺陷；修复后误报清零。此为真实缺陷-修复记录，非事后美化。

## 3. 锚点三级校验通过率（`verify_anchors.py` 实测）

| 案例 | 知识点数 | L1 存在性 | L2 一致性 | L3 语义相关性 |
|---|---|---|---|---|
| Attention | 10 | 10/10 = 100% | 9/9 = 100% | 1 通过 / 9 转人工 |
| LIGO | 10 | 10/10 = 100% | 10/10 = 100% | 0 通过 / 10 转人工 |
| 契约演练 mock | 5 | 5/5 = 100% | 5/5 = 100% | 0 通过 / 5 转人工 |

**L3 说明**：L3 用「关键词覆盖」做机器初筛；中文笔记对英文原文属跨语言，关键词无法直接覆盖，脚本按设计转 `needs_review`（人工语义复核），不计为失败。

## 4. 契约演练结论

`demo/contract-drill/` 严格按 `case.json → output_contract → result.json` 走六步：

- `output_contract` 缺失字段：**无**；`case_id` 一致：**是**；`status` 为合法终态：**是**；`sources`/`uncertainty`/`change_log`：**齐全**。
- 该演练是本地合成输入，**不是官方 DeepSeek Harness**，仅证明契约流程与工具链可运行。
- 机器可复核指标可用 `demo/evaluate_notes.py` 复算；本演练 `core_field_coverage=1.0`、`contract_field_coverage=1.0`、L1/L2=1.0、字面重复率=0。未提供基础 Agent 结果，因此不构成对照实验。

## 5. 额外压力测试与修复

quote 含图表编号而 content 不含时（`Table 1 reports 98% accuracy` vs `准确率 98%`），原脚本误报 `number_mismatch: ['1']`。已修复：数值比对前剔除 `Table/Figure/Fig./表/图/式` 编号；修复后该用例通过，mock 与 LIGO 回归均保持 L1/L2=100%。

后续又发现空 `knowledge_points` 时通过率汇总发生 `ZeroDivisionError`。现已统一为空集返回 `N/A`、退出码 0，并加入自测。新增 `scripts/check_contract.py` 检查契约字段缺失/空值、`case_id`、最终状态与附加元数据；mock 契约演练实测 `passed`。

## 6. 字段覆盖（人工核对）

两个真实论文案例的 `paper_card` 均覆盖 7 个核心字段：`research_question / objects_data / methods / key_findings / conclusions / limitations / preconditions_scope`。这是按字段字典人工核对的结果，未做自动化统计。

## 7. 未运行项（明确声明，不宣称结果）

| 项目 | 状态 | 原因 |
|---|---|---|
| 化学学科真实案例 | ❌ 未运行 | 尚未取得可公开分发的化学论文全文 |
| 生物学真实案例 | ❌ 未运行 | 同上 |
| 中文**真实论文**案例 | ❌ 未运行 | 本次仅完成中文合成样例回归 |
| 扫描件 / OCR 案例 | ❌ 未运行 | 仅有流程与处置规则，未做端到端实跑 |
| 双栏错序案例 | ❌ 未运行 | 同上 |
| 与基础 Agent 的对照实验 | ❌ 未运行 | 需在统一 harness 下跑两次，本轮未执行 |
| 效率（耗时）对比 | ❌ 未测量 | 无受控计时实验，**不提供百分比** |

> 上述「未运行」项在正式评测前应补齐；在此之前不以任何数字形式声称其效果。

## 8. 已知局限

1. **伪标题残留**：阿拉伯数字编号论文中，残页号/表格数值可能被误判为章节（Attention 的 `§4.33`）；规则已加「单级编号 ≤30 + 父编号必须已出现」约束，但无法 100% 消除。
2. **L3 跨语言**：中文笔记 + 英文原文时，L3 只能转人工，机器无法判定。
3. **OCR 依赖**：扫描件需 pdf-render + OCR，识别错误无法自动纠错，只能标注。
4. **无对照实验**：尚无「基础 Agent vs 本 Skill」的同条件量化对照，增益目前来自方法论证与逐条锚点可核验性，而非统计显著性。
5. **中文真实论文未实测**：中文编号目前只在合成样例验证，真实中文 PDF 的页眉、双栏与抽取噪声仍可能带来误报。

## 9. 复现方式

```bash
bash demo/reproduce.sh   # 下载两篇真实论文，抽骨架并校验；网络/工具失败会明确报错
```

或手动：

```bash
curl -sSL -o attention.pdf https://arxiv.org/pdf/1706.03762
curl -sSL -o ligo.pdf      https://arxiv.org/pdf/1602.03837
pdftotext attention.pdf attention.txt && pdftotext ligo.pdf ligo.txt
python3 scripts/extract_structure.py attention.txt
python3 scripts/verify_anchors.py demo/result.json attention.txt
```

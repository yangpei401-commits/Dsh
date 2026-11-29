# 演示与验证（demo）

本目录为对本 Skill（`../submission/SKILL.md`）的**实际运行记录**，不属于提交物，避免被视为"预置答案"。所有数字均可用 `scripts/verify_anchors.py` 复算。

## 目录内容

| 文件 | 说明 |
|---|---|
| `notes.md` / `result.json` | 案例① CS：*Attention Is All You Need*（arXiv:1706.03762），15 页，阿拉伯数字章节 |
| `ligo-2016/notes.md` / `ligo-2016/result.json` | 案例② 物理：*Observation of Gravitational Waves…*（arXiv:1602.03837，PRL 116,061102），16 页，罗马数字章节 |
| `benchmark.md` | **验证日志**：实测通过率 + 未运行项声明（不虚构） |
| `comparison.md` | 与基础 Agent 的**定性**对比 + 未测量项声明 |
| `self-check-report.md` | 一次三级校验 + 四问自检的完整记录 |
| `workflow.png` | 六步工作流 + 四问标准 + 三级校验 示意图 |
| `contract-drill/` | 契约级端到端 mock 演练（合成输入，非官方 Harness） |
| `reproduce.sh` | 一键下载两篇真实论文并复算骨架与锚点校验 |
| `evaluate_notes.py` | 机器可复核指标：字段/契约覆盖、锚点通过率、重复率；可选 base 对照 |

## 实测结论（可复算）

- 章节骨架：CS 案例 25 条（2 条已知表格伪标题误报）；物理案例 9 条（Roman 识别修复后误报 0）。
- 锚点校验：两案例 L1 存在性 **100%**、L2 一致性 **100%**；L3 语义相关性转人工（跨语言）。
- 中文合成样例：`一、/（一）` 11/11、`第X章` 4/4；真实中文论文未实测。
- 契约演练：`output_contract` 字段无缺失，case_id/状态/附加字段检查通过。

复算：
```bash
python3 ../submission/scripts/verify_anchors.py result.json /tmp/attention.txt
python3 ../submission/scripts/verify_anchors.py ligo-2016/result.json /tmp/ligo.txt
```

## 未运行项

化学/生物/中文/扫描件/双栏案例、以及与基础 Agent 的同条件对照与效率测量，**尚未运行**，详见 `benchmark.md` 第 5 节。在此之前不以数字声称其效果。

# 合成示例论文（契约演练产物）

> 本文件为本地契约演练的**合成示例输出**，不是平台正式案例结果。

- case_id：mock-contract-001　运行状态：success　语言：en

## 研究概览

- 研究问题：参数 α 对收敛速度的影响（§1 ¶1 p.1）
- 方法：Algorithm A，learning rate 0.01，α=2（§2 ¶1 p.1）
- 主要发现：Algorithm A 收敛快 3×（图2 p.1）；表1 报告准确率 98%（表1 p.1）
- 结论：Algorithm A 在所述范围内优于基线（§conclusion ¶1 p.1）
- 局限：增益仅在 α∈[0,5] 成立（§4 ¶1 p.1）

## 章节骨架

§abstract → §1 Introduction（§1.1 Motivation）→ §2 Method → §3 Results（§3.1 Accuracy）→ §4 Discussion → §conclusion

## 证据边界

- 未报告：真实数据集、真实实验环境；本演练使用合成文本。
- 无法判断：超出 α∈[0,5] 时是否仍成立。
- 机器可判定：契约字段覆盖、骨架、锚点 L1/L2；人工确认：结论概括与跨语言语义相关性。

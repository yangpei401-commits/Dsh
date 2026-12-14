# 统计方法选型与前提校验细则

> 目标：**先校验前提，再下结论**。前提不满足就换方法或明确标注边界，不要硬套参数检验。

## 1. 变量类型 → 分析目标 → 方法

| 数据结构 | 目标 | 首选方法 | 前提 | 前提不满足时的替代 |
|---|---|---|---|---|
| 数值 × 1 组 | 中心与离散 | 均值±SD / 中位数±IQR | — | 偏态时报告中位数+IQR |
| 数值 × 2 组 | 组间差异 | Student t | 每组正态 + 方差齐 | 方差不齐→Welch t；非正态→Mann-Whitney U |
| 数值 × ≥3 组 | 组间差异 | 单因素 ANOVA | 各组正态 + 方差齐 | 否则→Kruskal-Wallis |
| 数值 × 数值 | 相关 | Pearson r | 双变量正态、线性 | 否则→Spearman ρ |
| 数值(因) × 数值(自) | 预测/解释 | OLS 回归 | 线性、残差独立、等方差、低共线 | 变换变量；异方差→加权/稳健；非线性→说明边界 |
| 类别(因) × 混合(自) | 分类 | k-NN / 逻辑回归 | 划分方式明确 | 报告混淆矩阵与按类指标 |

## 2. 前提检验的具体做法

- **正态性**：每组 Shapiro-Wilk（3 ≤ n ≤ 5000）。p > 0.05 视为不拒绝正态。n 很大时结合直方图/Q-Q 图判断，不只看 p。
- **方差齐性**：Levene（≥2 组）。p > 0.05 视为方差齐。
- **独立性**：由采样设计保证；若数据有时间/批次结构，说明并考虑配对或重复测量方法。
- **样本量**：每组 n 过小（<3）或严重不均衡时，参数检验结论谨慎；写明。
- **多重比较**：≥3 组的事后两两比较必须校正。ANOVA 事后优先 Tukey HSD（`scipy.stats.tukey_hsd`）；不可用时对配对 t 检验做 Bonferroni/Holm 校正。非参数事后对 Mann-Whitney 做 Bonferroni/Holm 校正（`compare_groups(..., correction='bonferroni'|'holm')`）。报告**校正后 p**。`p_adjusted` 字段为校正后值。

## 3. 效应量与置信区间（不要只报 p 值）

| 方法 | 效应量 | 解释参考 |
|---|---|---|
| Student/Welch t | Cohen's d | 0.2 小 / 0.5 中 / 0.8 大 |
| Mann-Whitney U | rank-biserial r | 0.1 / 0.3 / 0.5 |
| ANOVA | η² | 0.01 / 0.06 / 0.14 |
| Kruskal-Wallis | ε² | 同上近似 |
| 相关 | r / ρ | 0.1 / 0.3 / 0.5 |

均值差异报 95% CI；相关报 95% CI；回归系数报 95% CI。

## 4. 描述统计的固定口径

- 连续变量：n、mean、sd、median、Q1、Q3、min、max、95% CI。
- 分类变量：每类计数与占比，缺失计数单列。
- 分组比较：每组上述指标 + 检验结果 + 效应量 + 校正后 p。

## 5. 用 `datasteps.py` 落地（避免手算）

- `describe_groups(df, group, value)` → 分组描述统计。
- `compare_groups(df, group, value, alpha, correction)` → 自动做 Shapiro/Levene，选 t/ANOVA/Mann-Whitney/Kruskal-Wallis，含效应量与事后比较。
- `correlation(df, columns, method)` → 相关矩阵 + p 值。
- `ols(df, y, features)` → OLS 系数/SE/t/p/CI/R²/调整 R²。

## 6. 报告要求

每个统计结论写清：**方法名、为什么选它、前提检验结果、统计量、p 值（校正后）、效应量、样本量、结论**。前提违背时写明"改用 X 方法 / 结论仅适用于 Y 条件"。

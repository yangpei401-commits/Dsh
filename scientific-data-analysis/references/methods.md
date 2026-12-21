# 统计方法选型与前提校验细则（v1.4）

> 目标：**先校验前提，再下结论**。前提不满足就换方法或明确标注边界，不要硬套参数检验。

## 1. 变量类型 → 分析目标 → 方法

| 数据结构 | 目标 | 首选方法 | 前提 | 前提不满足时的替代 |
|---|---|---|---|---|
| 数值 × 1 组 | 中心与离散 | 均值±SD / 中位数±IQR | — | 偏态时报告中位数+IQR |
| 数值 × 2 组 | 组间差异 | Student t | 每组正态 + 方差齐 | 方差不齐→Welch t；非正态→Mann-Whitney U |
| 数值 × ≥3 组 | 组间差异 | 单因素 ANOVA | 各组正态 + 方差齐 | 否则→Kruskal-Wallis |
| 数值 × 2（配对） | 前后差异 | 配对 t | 差值近似正态 | 否则→Wilcoxon 符号秩 |
| 数值 × 数值 | 相关 | Pearson r | 双变量近似正态、线性 | 否则→Spearman ρ（两者均给 95% CI） |
| 数值(因) × 数值(自) | 预测/解释 | OLS 回归 | 线性、残差独立、等方差、低共线 | 变换变量；异方差→稳健/加权；非线性→说明边界 |
| 类别(因) × 混合(自) | 分类 | k-NN / 逻辑回归（OvR） | 分层划分、标准化 | 报告混淆矩阵、按类 P/R/F1、macro F1 与交叉验证 |
| 多数值变量（无标签） | 分群 | KMeans（k-means++） | 标准化、k 预先指定 | 肘部法 + 轮廓系数选 k；特征缩放写入报告 |
| 分类 × 分类 | 关联 | 卡方检验（2×2 且期望<5 用 Fisher） | 期望频数 ≥5 | 报告 Cramér's V 与最小期望频数 |

## 2. 前提检验的具体做法

- **正态性**：每组 Shapiro-Wilk（3 ≤ n ≤ 5000，`compare_groups` 内 `normality_p`；配对为差值 Shapiro `shapiro_diff_p`；回归为残差 `residual_shapiro_p`）。p > 0.05 视为不拒绝正态。n 很大时结合 Q-Q 图与效应量判断，不只看 p。
- **方差齐性**：Levene（≥2 组，`levene_p`）。p > 0.05 视为方差齐。
- **独立性**：由采样设计保证；若数据有时间/批次结构，说明并考虑配对或重复测量方法（本 Skill 提供配对检验，不含混合效应模型，需在局限性说明）。
- **样本量**：每组 n 过小（<3）或严重不均衡时，参数检验结论谨慎；写明。
- **共线性**：OLS 报告每特征 VIF 与条件数；VIF > 5/10 或条件数过大时提示共线，不要过度解释系数符号。
- **异方差/自相关**：OLS 报告 Breusch-Pagan p 与 Durbin-Watson（约 2 为无自相关）。
- **多重比较**：≥3 组的事后两两比较必须校正。ANOVA 事后优先 Tukey HSD（`scipy.stats.tukey_hsd`）；不可用时对独立两组 t 检验做 Bonferroni/Holm 校正。非参数事后对 Mann-Whitney 做 Bonferroni/Holm 校正（`compare_groups(..., correction='bonferroni'|'holm'|'fdr_bh')`）。报告**校正后 p**（`p_adjusted`）；探索性 auto 比较另给表内 BH-FDR 列 `p_adjusted_bh_global`。
- **分类评估**：默认 80/20 分层划分（固定 `random_state`）并另做 5 折分层交叉验证；类别不平衡时看 macro F1 与每类 recall，不能只看 accuracy。逻辑回归额外报告 ROC-AUC（二分类）或 macro OvR AUC、标准化系数；留出与 CV 口径必须分开命名（`logistic_test_*` vs `knn_cv_*`），裸 `accuracy` 需说明采用哪一个。
- **聚类评估**：KMeans 运行 `n_init` 次取最小 inertia；报告轮廓系数（>0.5 结构清晰，0.25–0.5 中等，<0.25 弱）与各簇样本量；`cluster_profile` 给各簇特征均值/SD/95% CI，`pca_transform`/`plot_pca` 辅助解释；聚类标签无顺序含义，不能直接当分类真值。
- **单位与量纲**：`check_schema(..., units=..., actual_units=...)` 记录期望/实际单位；`convert_units` 支持长度/质量/体积/时间/温度换算；换算必须写入报告与账本，不得静默统一。
- **数据审计**：`duplicate_report`（重复组/冲突列/示例）、`missing_report`（逐列/完整行/模式/分组缺失率）、`outlier_report`（IQR 计数）先审计再决定规则；缺失机制（MCAR/MAR）只能基于设计讨论，不能仅凭数据断言。

## 3. 效应量与置信区间（不要只报 p 值）

| 方法 | 效应量 | 解释参考 |
|---|---|---|
| Student/Welch t | Cohen's d | 0.2 小 / 0.5 中 / 0.8 大 |
| 配对 t | Cohen's d_z | 同上 |
| Mann-Whitney U / Wilcoxon | rank-biserial r | 0.1 / 0.3 / 0.5 |
| ANOVA | η² | 0.01 / 0.06 / 0.14 |
| Kruskal-Wallis | ε² | 同上近似 |
| 2×2/列联表 | Cramér's V | 0.1 / 0.3 / 0.5 |

- 均值差报 95% CI（`compare_groups` 的 `ci95_low/high`；事后两两也带 `mean_diff`/CI/`cohen_d`）。
- 相关报 r、p、95% CI 与每对 n（Fisher z 近似；Spearman 的 CI 为基于 n 的近似，报告时注明）。
- 回归系数报 95% CI；模型报 R² 与 adjusted R²。
- 分类报每类 P/R/F1、macro/weighted F1；聚类报 silhouette 与簇大小。

## 4. 描述统计的固定口径

- 连续变量：n、mean、sd、median、Q1、Q3、min、max、95% CI。
- 分类变量：每类计数与占比，缺失计数单列。
- 分组比较：每组上述指标 + 检验结果 + 效应量 + 校正后 p。
- 清洗影响：清洗前后行数、缺失率、均值/中位数变化，判断结论方向是否改变。

## 5. 用 `datasteps.py` 落地（避免手算）

- `describe_groups(df, group, value)` → 分组描述统计。
- `compare_groups(df, group, value, alpha, correction)` → 自动 Shapiro/Levene，选 t/ANOVA/Mann-Whitney/Kruskal-Wallis，含效应量与事后比较（两两效应量/CI）。
- `compare_paired(df, before, after)` → 配对 t / Wilcoxon + 效应量 + CI。
- `correlation(df, columns, method, nan_policy)` → r、p、95% CI、每对 n。
- `ols(df, y, features)` → 系数/SE/t/p/CI/R²/调整 R² + `diagnostics`（残差 Shapiro、Durbin-Watson、Breusch-Pagan、VIF、条件数）。
- `train_test_evaluate_classifier(...)` / `cross_validate_classifier(...)` → 分类指标。
- `kmeans(...)` / `elbow_curve(...)` / `silhouette_score(...)` → 聚类与选 k。
- `categorical_association(df, row, col)` → 卡方/Fisher + Cramér's V。
- `merge_with_report(...)`、`check_schema(...)`、`detect_sentinels(...)` → 对齐与清洗前检查；`duplicate_report`/`missing_report`/`outlier_report` 先审计；`convert_units`/`check_units` 处理单位；`coerce_datetime`/`encode_categorical` 处理时间与类别入模。
- `cluster_profile(...)` / `pca_transform(...)` / `plot_pca(...)` → 聚类画像与降维可视化；`plot_roc_curve(...)` → 二分类 ROC/AUC。

## 6. 报告要求

每个统计结论写清：**方法名、为什么选它、前提检验结果、统计量、p 值（校正后）、效应量与 95% CI、样本量、结论**。前提违背时写明“改用 X 方法 / 结论仅适用于 Y 条件”；分类/聚类需写明划分/标准化/随机种子。

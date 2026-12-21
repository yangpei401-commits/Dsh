# 图表选型细则（v1.4）

> 铁律：**图不能放大或掩盖差异**。坐标轴、误差棒、聚合层级、样本量必须与底层数据一致，与统计结论同源。每张图同时保存绘图底层数据 CSV（`<stem>_data.csv`），便于从图回溯到数字与数据行。

## 1. 按数据形态与结论意图选图

| 数据形态 | 结论意图 | 图型 | 注意 |
|---|---|---|---|
| 单连续变量 | 分布形状 | 直方图 / KDE | 分箱数合适，标注 n |
| 单连续变量 | 正态性检查 | 正态 Q-Q 图 | 偏离直线提示偏态/重尾 |
| 单连续变量 | 中心+离散+异常 | 箱线图 | 标注离群点、n |
| 连续 × 分组 | 组间比较 | 箱线/小提琴 + 抖动点 | 误差与统计口径一致，标注各组 n |
| 连续 × 分组 | 均值±误差 | 带误差棒柱状图 | 误差棒=SD/SE/CI 必须写明，样本量标注 |
| 连续 × 连续 | 关系/相关 | 散点图（`show_trend=True` 带线性拟合+Pearson 标注） | 非正态/异常值明显时改 Spearman 并注明 |
| 回归模型 | 前提诊断 | 残差-拟合图 + Q-Q 图 | 检查异方差/非线性/离群点 |
| 分类模型 | 错误结构 | 混淆矩阵热图 | 行=真实、列=预测，标题写 accuracy 与 n |
| 二分类模型 | 区分能力 | ROC 曲线 + AUC | 标注正类标签与样本量 |
| 聚类 | 选 k | 肘部曲线（inertia + silhouette） | 两轴含义写清 |
| 聚类/降维 | 分群结构 | PCA 得分图（PC1 vs PC2 + 解释方差%） | 标注是否标准化、解释方差比例 |
| 分类构成 | 占比 | 堆叠柱（饼图慎用） | 标注各段数值与总数 |
| 时间序列 | 趋势 | 折线图 | 时间轴真实间隔，不隐去断点 |
| 多连续变量 | 相关结构 | 相关热图 | 标注 r 值，颜色刻度固定 [-1,1] |

## 2. 必须遵守的规则

1. **坐标轴**：标变量名+单位；连续轴从合理起点开始，但**不要为了“好看”截断轴掩盖差异**；若必须截断，明确标注断裂处。
2. **误差表示**：写明是 SD、SE 还是 95% CI；不同图之间同一统计量用同一口径。`plot_bar_error` 的 `error` 参数写入图标题与数据 CSV 的 `error_used`。
3. **聚合层级**：图上的聚合（均值/中位数/占比）与正文统计一致；不要在同一图混用不同聚合。
4. **样本量**：每张图上能标就标 n（每个分组/每个条件）。
5. **颜色**：分组用色盲友好配色；同类变量用同一色系；不引入无信息量的颜色渐变。
6. **图例与标注**：图例、单位、显著性标注与统计结果一致；显著性星号需注明对应 p 值与校正方法。
7. **底层数据**：保留 `*_data.csv`（相关热图另有 `_corr_r/_corr_p/_corr_n.csv`，混淆矩阵 `_confusion.csv`），并在 `evidence.plot_data_csv` 中列出。

## 3. 用 `datasteps.py` 落地

- `plot_distribution(df, column, out)` → 直方图。
- `plot_group_comparison(df, group, value, out)` → 箱线图+抖动点+每组 n。
- `plot_bar_error(df, group, value, out, error='ci95'|'sd'|'se')` → 误差棒柱状图。
- `plot_scatter(df, x, y, out, color_by=None, show_trend=True)` → 散点图（缺失分组保留为 NA；数值 x/y 自动加线性拟合并注明 r/p）。
- `plot_correlation_heatmap(df, columns, out, method)` → 相关热图（保存 r/p/n CSV）。
- `plot_residual_diagnostics(df, y, features, out)` → 残差-拟合 + Q-Q 图。
- `plot_qq(df, column, out)` → 单变量正态 Q-Q 图。
- `plot_confusion_matrix(metrics, out)` → 分类混淆矩阵。
- `plot_elbow_curve(curve, out)` → 聚类肘部曲线。
- `plot_time_series(df, time_col, value_col, out, color_by=None)` → 时间序列折线图（自动解析日期并排序）。
- `plot_roc_curve(y_true, y_score, out, pos_label=None)` → 二分类 ROC + AUC（保存 fpr/tpr/threshold CSV）。
- `plot_pca(df, features, out, color_by=None)` → PCA 得分图（返回解释方差比例，保存得分 CSV）。

说明：所有 `out` 均支持相对文件名（目录默认 `.`）；中文标签自动回退 CJK 字体，若系统无 CJK 字体则首次绘图给出警告（需在报告中说明或改用英文标签）。输出 PNG 到 `/app/output/figures/`，同时保留绘图代码与数据 CSV，保证可复现。`auto_analyze.py` 默认只生成关键探索图（每表约 6–8 张）；完整图型按任务用上述函数补画。

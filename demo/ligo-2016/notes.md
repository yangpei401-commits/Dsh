# Observation of Gravitational Waves from a Binary Black Hole Merger（演示运行②，物理）

> 本 Skill 物理学科实测：PRL 116, 061102 (2016)，arXiv:1602.03837。锚点为 arXiv v 版 PDF 页码。本文件为方法演示，非平台正式案例答案。

- 作者：B. P. Abbott et al.（LIGO Scientific & Virgo Collaboration）　年份：2016　出处：Phys. Rev. Lett. 116, 061102　DOI：10.1103/PhysRevLett.116.061102　语言：en
- 运行状态：success
- 学科模板：physics（公式/装置图/数据图锚点）

## 一、研究概览（论文卡片）

| 字段 | 内容 |
|---|---|
| 研究问题 | 能否直接探测到广义相对论预言的引力波，并识别其天体物理起源（§I ¶1 p.1；摘要 p.1） |
| 对象与数据 | 2015-09-14 09:50:45 UTC 两台 Advanced LIGO 探测器（Hanford H1 / Livingston L1）同时观测到的瞬态信号 GW150914（摘要 p.1；§II p.2） |
| 方法（含条件） | 匹配滤波（matched-filter）分析，约 250,000 个致密双星波形模板；双搜索：binary coalescence 与 generic transient（§V p.5-7；p.7） |
| 主要发现 | 信噪比 SNR=24；虚警率 <1 次/203,000 年，显著性 >5.1σ（摘要 p.1；§V p.6-7）；波形与双黑洞旋进-并合-铃宕吻合（摘要 p.1） |
| 结论 | 首次直接探测引力波，首次观测双黑洞并合，证实恒星质量双黑洞系统存在（摘要 p.1；§VIII p.8） |
| 局限 | 仅两台探测器在观测（Virgo 当时升级中），源参数为 90% 可信区间估计，存在系统/统计不确定度（§III p.3；摘要 p.1） |
| 前提与适用范围 | 结论依赖波形模型与噪声估计；显著性依赖背景估计方法；参数（质量/距离）为模型反演值（§V-VI p.5-7） |

## 二、章节骨架与对齐摘要（罗马数字章节 → 脚本已支持）

### §I I. INTRODUCTION（p.1）
- 目的：回顾 1916 年 Einstein 引力波预言与探测历史，引出直接探测目标。
- 承接：为 §II 的事件观测提供理论背景。

### §II II. OBSERVATION（p.2）
- 目的：报告 GW150914 的联合观测与匹配滤波结果。
- 结果：SNR 24；两探测器先后到达；与双黑洞波形吻合（摘要 p.1；Fig.1 p.2）。

### §III III. DETECTORS（p.3）
- 目的：说明 Advanced LIGO 探测器配置与灵敏度。
- 局限：Virgo 未参与（升级中）（p.3）。

### §IV IV. DETECTOR VALIDATION（p.5）
- 目的：排除仪器伪信号（instrumental artifact）。
- 结论：环境与仪器涨落不足以解释该信号（p.5）。

### §V V. SEARCHES（p.5-7）
- 方法：两类搜索；约 250,000 模板（p.7）。
- 结果：binary coalescence 5.1σ、generic transient 4.6σ（p.6）；ρ̂c=23.6 高于任何背景事件（p.7）。

### §VI VI. SOURCE DISCUSSION（p.7）
- 结果：源参数（表 I p.7）；初始质量 36/29 M☉、最终 62 M☉、辐射 3.0 M☉c²、距离 410 Mpc（摘要 p.1；表I p.7）。

### §VII VII. OUTLOOK（p.8）
- 结论：未来灵敏度提升可探测类似事件的 3 倍距离（p.8）。

### §VIII VIII. CONCLUSION（p.8）
- 结论：首次直接探测引力波与双黑洞并合（摘要 p.1；p.8）。

## 三、知识点条目（节选，物理模板）

| id | 类型 | 内容 | 锚点 | 状态/置信度 |
|---|---|---|---|---|
| kp-001 | variable | 峰值引力波应变 1.0×10⁻²¹ | 摘要 ¶1 p.1 | confirmed/high |
| kp-002 | variable | 信号频率 35–250 Hz | 摘要 ¶1 p.1 | confirmed/high |
| kp-003 | variable | 匹配滤波 SNR = 24 | 摘要 ¶1 p.1 | confirmed/high |
| kp-004 | variable | 虚警率 <1/203,000 年，显著性 >5.1σ | 摘要 ¶1 p.1；§V p.7 | confirmed/high |
| kp-005 | method | 双搜索：binary coalescence 5.1σ、generic transient 4.6σ | §V p.6 | confirmed/high |
| kp-006 | variable | 光度距离 410(+160/−180) Mpc，z=0.09 | 摘要 ¶1 p.1；表I p.7 | confirmed/high |
| kp-007 | variable | 初始黑洞质量 36 M☉、29 M☉；最终 62 M☉ | 摘要 ¶1 p.1；表I p.7 | confirmed/high |
| kp-008 | variable | 3.0 M☉c² 以引力波辐射 | 摘要 ¶1 p.1 | confirmed/high |
| kp-009 | method | 约 250,000 个波形模板，ρ̂c=23.6 | §V p.7 | confirmed/high |
| kp-010 | finding | 首次直接探测引力波、首次双黑洞并合观测 | 摘要 ¶1 p.1；§VIII p.8 | confirmed/high |

> 术语归一化：`GW150914`（事件名）与"该信号"同指；`M☉`（太阳质量）、`Mpc`（百万秒差距）为物理单位，保留原符号；`ρ̂c` 为检测统计量。

## 四、证据与边界

- 未报告：本演示未核对补充材料中的完整参数后验分布（仅取摘要/表 I 的点估计与 90% 区间）。
- 无法判断：显著性 5.1σ 依赖背景估计方法，本演示未独立重算。
- 材料冲突：两处虚警率口径不同（摘要"<1/203,000 年" vs §V 某搜索"1/8,400 年"），属**不同搜索类**，非矛盾——已按 `note` 记录差异来源。
- 机器可判定字段：章节结构、数值、锚点页码、quote 一致性。
- 必须人工确认字段：结论概括、局限归纳、单位与符号归一化。

## 五、变更记录

- step 1：下载 arXiv PDF，pdftotext 抽取（74,849 字符，16 页）。
- step 2：`extract_structure.py` 抽取骨架——首次暴露"罗马数字章节未识别"缺陷，已修复（支持 I./II. 并过滤页眉/单位行），复跑得 §I–§VIII + ACKNOWLEDGMENTS。
- step 3：逐章抽取，按物理模板记录公式/装置图/数据图锚点。
- step 4：自检四问通过；标注"不同搜索类虚警率差异"与未复现项。

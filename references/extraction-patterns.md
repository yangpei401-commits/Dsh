# 抽取句法模式表（Extraction Patterns）

供 SKILL.md 第 2 步"逐章精读与抽取"查阅。主文件只列要点，本表给出完整的句法模式、非标准变体与抽取输出。

> **语言适配**：下列句法模式以英文为例；中文论文用对应表述（"我们研究/提出/采用…""结果表明…""结论是…""局限在于…"）。他语种同理，按**语义角色**（目的/方法/结果/结论/局限）识别，不逐词匹配。识别不出显式句法时，从段落主旨推断该四要素，并在 `extraction_basis` 标 `semantic`（语义抽取），而非当成"确证事实"。

## 2.1 研究问题识别规则

| 模式 | 例句 | 抽取目标 |
|---|---|---|
| "We investigate/study/examine..." | "We study the effect of X on Y" | 研究对象+目标 |
| "The goal/objective is to..." | "Our goal is to improve Z" | 研究目标 |
| "This paper addresses..." | "This paper addresses the problem of..." | 研究问题 |
| "To solve/resolve/overcome..." | "To solve the convergence issue" | 待解决问题 |
| "We present/propose/describe..." | "We present a novel approach to..." | 研究内容 |
| "The aim/purpose is..." | "The aim of this work is..." | 研究目的 |

**非标准表述变体**：propose/present/introduce/describe/investigate/study/examine/explore/address

抽取输出：`研究对象 + 研究目标 + 待解决问题`，锚点指向含上述模式的段落。

## 2.2 方法抽取规则

| 模式 | 例句 | 抽取目标 |
|---|---|---|
| "We propose/present/introduce..." | "We propose Algorithm A" | 方法名+核心思想 |
| "Our approach/method is based on..." | "Our method is based on attention" | 方法基础 |
| "The algorithm consists of..." | "The algorithm consists of 3 steps" | 方法步骤 |
| "Parameters/settings: ..." | "learning rate = 0.01" | 参数条件 |
| "We develop/design/construct..." | "We develop a framework for..." | 方法构建 |
| "Our technique/framework/system..." | "Our framework uses..." | 方法组成 |

**非标准表述变体**：method/approach/technique/algorithm/framework/system/model

抽取输出：`方法名 + 核心思想 + 关键参数 + 假设条件`，每个参数单独成条并带锚点。

## 2.2.1 数据/实验设置抽取规则

| 模式 | 例句 | 抽取目标 |
|---|---|---|
| "We use/evaluate on...dataset" | "We evaluate on WMT 2014" | 数据集名称+版本 |
| "The dataset contains/consists of..." | "36M sentences" | 数据规模 |
| "Training/validation/test split..." | "80/10/10 split" | 数据划分 |
| "We train for N epochs/steps..." | "100 epochs" | 训练轮数 |
| "Batch size / learning rate..." | "batch size = 32" | 训练超参 |
| "Hardware: ..." | "8 GPUs" | 硬件配置 |
| "Evaluation metric..." | "BLEU score" | 评估指标 |
| "Baseline comparison..." | "compared to LSTM" | 对比基线 |

抽取输出：`数据集 + 规模 + 划分 + 训练配置 + 硬件 + 评估指标 + 基线`，每项单独成条并带锚点。

**实验条件完整性检查**：
- [ ] 数据集名称与版本
- [ ] 数据规模（样本数/句对数/图像数）
- [ ] 数据划分（训练/验证/测试比例）
- [ ] 训练超参（epochs/batch size/learning rate）
- [ ] 硬件配置（GPU数量/型号/训练时长）
- [ ] 评估指标（准确率/BLEU/F1等）
- [ ] 对比基线（与哪些方法比较）

## 2.3 结果抽取规则

| 模式 | 例句 | 抽取目标 |
|---|---|---|
| "Table X shows/reports..." | "Table 2 shows 28.4 BLEU" | 表格号+数值+含义 |
| "Figure X illustrates..." | "Figure 3 shows convergence" | 图号+趋势/结论 |
| "We achieve/obtain/reach..." | "We achieve 95% accuracy" | 性能数值+指标 |
| "Compared to/with..." | "2× faster than baseline" | 对比对象+改进幅度 |
| "We observe/find/demonstrate..." | "We observe that X increases..." | 观察结果 |
| "The results show/indicate..." | "The results show that..." | 结果总结 |

**非标准表述变体**：achieve/obtain/reach/observe/find/demonstrate/show/indicate/reveal

抽取输出：`数值/趋势 + 指标 + 对比基准 + 图表号`，数值必须引用原文原句。

## 2.4 结论与局限抽取规则

| 模式 | 例句 | 抽取目标 |
|---|---|---|
| "In conclusion/summary..." | "In conclusion, our method..." | 总结性论断 |
| "We demonstrate/show that..." | "We show that X outperforms Y" | 核心结论 |
| "Limitations include..." | "Limitations: small sample size" | 作者自述局限 |
| "However/although..." | "However, this only holds for..." | 隐含限制条件 |
| "Future work..." | "Future work will explore..." | 研究展望 |

抽取输出：`结论 + 成立前提 + 适用范围 + 局限`，局限区分"作者自述"与"观察所得"。

# 学科定制字段模板（Discipline-Specific Templates）

不同学科的论文在方法、数据、结果的表述上有显著差异。本文件为四个主要学科提供定制化的字段抽取模板与关注点。

## 1. 计算机科学（CS / AI / ML）

### 核心字段增强

| 字段 | CS 特定关注点 | 例句模式 |
|---|---|---|
| `research_question` | 任务类型（分类/生成/回归/检索） | "We address the task of..." |
| `objects_data` | 数据集名称+规模+划分 | "We evaluate on ImageNet (1.2M images)" |
| `methods` | 模型架构+超参+训练策略 | "Transformer with 12 layers, lr=1e-4" |
| `key_findings` | 性能指标+SOTA对比 | "achieves 95.2% accuracy, +2.1% over BERT" |
| `preconditions_scope` | 数据分布、任务边界、计算资源 | "only tested on English text" |

### CS 特有锚点

- **代码/伪代码**：`算法1 p.4` / `Algorithm 1 p.4`
- **模型架构图**：`图1 p.3` / `Figure 1 p.3`
- **消融实验**：`表3 p.7` / `Table 3 p.7`

### CS 常见陷阱

- 超参数分散在多处（正文+附录+脚注），需全文搜索。
- 性能指标可能有多个（准确率/F1/AUC），需全部记录。
- 消融实验（ablation study）是方法有效性的关键证据，不可遗漏。

## 2. 物理学（Physics）

### 核心字段增强

| 字段 | 物理特定关注点 | 例句模式 |
|---|---|---|
| `research_question` | 理论问题/实验现象 | "We investigate the phase transition..." |
| `objects_data` | 实验装置/模拟系统/观测数据 | "Using the LHC detector..." |
| `methods` | 理论模型+数值方法+实验技术 | "Monte Carlo simulation with..." |
| `key_findings` | 物理量测量值+理论预测对比 | "measured mass = 125.3 GeV" |
| `preconditions_scope` | 近似条件、适用能标、对称性假设 | "in the thermodynamic limit" |

### 物理特有锚点

- **公式**：`式(3) p.5` / `Eq.(3) p.5`（物理公式是核心）
- **实验装置图**：`图2 p.4` / `Figure 2 p.4`
- **数据图**：`图5 p.8` / `Figure 5 p.8`（能谱/散射截面等）

### 物理常见陷阱

- 公式中的符号定义分散，需建立符号表（`glossary`）。
- 单位与量纲必须保留（GeV、nm、K）。
- 近似条件（如平均场近似、玻恩近似）是结论成立的前提，必须记录。

## 3. 化学（Chemistry）

### 核心字段增强

| 字段 | 化学特定关注点 | 例句模式 |
|---|---|---|
| `research_question` | 反应机理/材料性质/合成路径 | "We study the catalytic mechanism of..." |
| `objects_data` | 化合物/材料/反应体系 | "Using MOF-5 as catalyst..." |
| `methods` | 合成方法+表征技术+计算方法 | "XRD, NMR, DFT calculations" |
| `key_findings` | 产率/选择性/性能参数 | "yield = 85%, selectivity > 99%" |
| `preconditions_scope` | 反应条件（温度/压力/溶剂） | "at 80°C under N2 atmosphere" |

### 化学特有锚点

- **反应式**：`式(1) p.3` / `Scheme 1 p.3`
- **表征谱图**：`图3 p.6` / `Figure 3 p.6`（NMR/IR/XRD）
- **性能表**：`表2 p.7` / `Table 2 p.7`

### 化学常见陷阱

- 反应条件（温度、压力、溶剂、催化剂用量）是结论的前提，必须完整记录。
- 产率与选择性可能因条件不同而变化，需注明条件。
- 化合物命名可能有多种（IUPAC/俗名/缩写），需归一化。

## 4. 生物学/医学（Biology / Medicine）

### 核心字段增强

| 字段 | 生物/医学特定关注点 | 例句模式 |
|---|---|---|
| `research_question` | 生物学机制/临床问题 | "We investigate the role of gene X in..." |
| `objects_data` | 生物样本/细胞系/动物模型/患者队列 | "Using HEK293 cells..." / "n=120 patients" |
| `methods` | 实验技术+统计方法+伦理审批 | "Western blot, qPCR, IRB approved" |
| `key_findings` | 生物学效应+统计显著性 | "p < 0.01, fold change = 2.5" |
| `preconditions_scope` | 样本量、人群特征、实验条件 | "only in male mice, 8 weeks old" |

### 生物/医学特有锚点

- **实验流程图**：`图1 p.3` / `Figure 1 p.3`
- **统计表**：`表1 p.5` / `Table 1 p.5`（临床特征表）
- **生存曲线/柱状图**：`图4 p.7` / `Figure 4 p.7`

### 生物/医学常见陷阱

- 样本量（n值）与统计功效是结论可靠性的关键，必须记录。
- 人群特征（年龄、性别、疾病分期）限制结论的外推性。
- 伦理审批（IRB/IACUC）是合规性要求，需记录。

## 5. 跨学科通用规则

### 字段优先级

| 优先级 | 字段 | 原因 |
|---|---|---|
| P0 | `research_question`、`methods`、`key_findings`、`preconditions_scope` | 核心骨架，缺失则笔记不可用 |
| P1 | `objects_data`、`conclusions`、`limitations` | 完整性要求 |
| P2 | `glossary`、`figure_table_index` | 可复用性增强 |

### 学科判断方法

1. **从标题/摘要判断**：关键词如 "neural network"（CS）、"phase transition"（物理）、"catalytic"（化学）、"gene expression"（生物）。
2. **从期刊/会议判断**：NeurIPS/ICML（CS）、PRL/Nature Physics（物理）、JACS/Angew（化学）、Cell/Nature Medicine（生物）。
3. **从方法章节判断**：使用 "TensorFlow/PyTorch"（CS）、"Monte Carlo/DFT"（物理/化学）、"Western blot/qPCR"（生物）。

### 学科切换策略

若论文跨学科（如计算生物学），**同时应用多个学科的模板**，字段取并集，锚点格式统一。

## 6. 使用示例

**CS 论文**：
```json
{
  "discipline": "CS",
  "objects_data": "ImageNet (1.2M images, 1000 classes), train/val/test = 1.2M/50k/100k",
  "methods": [
    {"name": "ResNet-50", "condition": "50 layers, lr=0.1, batch=256, 90 epochs", "anchor": "§3 ¶2 p.4"}
  ],
  "key_findings": ["Top-1 accuracy = 76.5%, +1.2% over baseline（表2 p.6）"]
}
```

**化学论文**：
```json
{
  "discipline": "Chemistry",
  "objects_data": "MOF-5 catalyst, benzene + ethylene reaction system",
  "methods": [
    {"name": "Catalytic reaction", "condition": "80°C, 1 atm, N2 atmosphere, 12h", "anchor": "§2.3 ¶1 p.4"}
  ],
  "key_findings": ["Yield = 85%, selectivity > 99%（表2 p.7）"]
}
```

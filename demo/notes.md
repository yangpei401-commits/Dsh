# Attention Is All You Need（演示运行，非正式案例）

> 本文为对本 Skill 的实际演示：用 `submission/SKILL.md` 的六步工作流处理 arXiv:1706.03762（Vaswani et al. 2017）。锚点按 `§章节 ¶段落 p.页码` 标注，页码为 arXiv v7 PDF 页码。仅作方法演示，不代表平台正式案例答案。

- 作者：Ashish Vaswani 等　年份：2017　出处：NeurIPS 2017　语言：英文
- 运行状态：success

## 一、研究概览（论文卡片）

| 字段 | 内容 |
|---|---|
| 研究问题 | 能否用**纯注意力机制**（去掉循环与卷积）构建序列转导模型，并在保持质量的同时提高并行度、降低训练成本（§Abstract ¶1 p.1；§1 ¶1 p.2） |
| 对象与数据 | 两个机器翻译任务：WMT 2014 英译德（约 4.5M 句对）、英译法（36M 句对，32000 词表）；另有 WSJ 英语成分句法解析（§5.1 ¶1 p.7；§6.3 ¶1 p.9） |
| 方法（含条件） | Transformer：编码器-解码器各 N=6 层、d_model=512、h=8 头、d_k=d_v=64、d_ff=2048（§3.1 ¶1 p.3；§3.2 ¶3 p.5）；正弦位置编码（§3.5 ¶1 p.6）；Adam β1=0.9、β2=0.98、ε=10⁻⁹，warmup 4000 步（§5.3 ¶1 p.7）；dropout P_drop=0.1、标签平滑 ε_ls=0.1（§5.4 ¶1 p.8） |
| 主要发现 | EN-DE 达 28.4 BLEU，超过含集成在内的既有最佳 2+ BLEU（§Abstract ¶1 p.1；表2 p.8）；EN-FR 单模型 SOTA 41.8 BLEU，训练 3.5 天/8 GPU（§Abstract ¶1 p.1；表2 p.8）；句法解析 92.7 F1（表4 p.10） |
| 结论 | 首个完全基于注意力、以多头自注意力替换循环层的序列转导模型（§7 ¶1 p.10） |
| 局限 | 注意力仅在少量方向可解释，结论为初步观察（§6.3 ¶2 p.9-10，原句“we performed only a small number of experiments…”）；模型选择/正则化仅做了小规模实验搜索（§6.3 p.9） |
| 前提与适用范围 | 增益结论限定于所报告的 WMT 2014 两个任务与 WSJ 句法解析任务；正则化与模型变体结论来自小规模消融（§6.2–6.3 p.8-9） |

## 二、章节骨架与对齐摘要

骨架来自论文自身标题（脚本 `extract_structure.py` 抽取，Agent 核对）：

### §Abstract（p.1）
- 目的：概括全文贡献与关键数值。
- 结果：提出 Transformer，EN-DE 28.4 BLEU、EN-FR 41.8 BLEU。
- 关键锚点：§Abstract ¶1 p.1。

### §1 Introduction（p.2）
- 目的：指出循环/卷积模型并行度与长程依赖的限制，引出注意力替代方案。
- 承接：为 §2 的注意力定义、§3 的架构铺路。

### §2 Background（p.2）
- 目的：定义自注意力、多头注意力与位置编码，作为后续架构的组件。

### §3 Model Architecture（p.2–6）
- 目的：给出 Transformer 完整架构与各项超参。
- 方法：§3.1 堆叠层（N=6、d_model=512）；§3.2 多头注意力（h=8、d_k=d_v=64）；§3.3 前馈（d_ff=2048）；§3.4 嵌入与 softmax；§3.5 正弦位置编码。
- 承接：§2 的组件在此组装为完整模型。

### §4 Why Self-Attention（p.6）
- 目的：从计算复杂度、可并行度、长程依赖路径长度三方面论证自注意力优于循环/卷积。

### §5 Training（p.7）
- 方法：§5.1 数据与批处理；§5.2 硬件与调度（8 GPU、3.5 天）；§5.3 Adam 与 warmup；§5.4 正则化（dropout 0.1、标签平滑 0.1）。

### §6 Results（p.8–10）
- 结果：§6.1 机器翻译（表2：28.4/41.8 BLEU）；§6.2 模型变体消融（表3）；§6.3 句法解析（表4：92.7 F1）。

### §7 Conclusion（p.10）
- 结论：首个纯注意力序列转导模型；展望扩展到图像、音频、视频等。

## 三、知识点条目（节选）

| id | 类型 | 内容 | 锚点 | 状态/置信度 |
|---|---|---|---|---|
| kp-001 | variable | 编码器/解码器层数 N=6 | §3.1 ¶1 p.3 | confirmed/high |
| kp-002 | variable | d_model=512，d_ff=2048 | §3.1 ¶1 p.3；§3.3 p.5 | confirmed/high |
| kp-003 | variable | 注意力头数 h=8，d_k=d_v=d_model/h=64 | §3.2 ¶3 p.5 | confirmed/high |
| kp-004 | method | 位置编码用正弦/余弦函数 | §3.5 ¶1 p.6（式 PE） | confirmed/high |
| kp-005 | variable | Adam β1=0.9、β2=0.98、ε=10⁻⁹，warmup 4000 步 | §5.3 ¶1 p.7 | confirmed/high |
| kp-006 | variable | dropout P_drop=0.1，标签平滑 ε_ls=0.1 | §5.4 ¶1 p.8 | confirmed/high |
| kp-007 | finding | EN-DE 28.4 BLEU，超既有最佳 2+ BLEU | §Abstract ¶1 p.1；表2 p.8 | confirmed/high |
| kp-008 | finding | EN-FR 单模型 41.8 BLEU，8 GPU 训练 3.5 天 | §Abstract ¶1 p.1；表2 p.8 | confirmed/high |
| kp-009 | finding | WSJ 句法解析 92.7 F1 | 表4 p.10 | confirmed/high |
| kp-010 | limitation | 注意力可解释性仅少量方向被初步观察 | §6.3 ¶2 p.9-10 | confirmed/medium |

> 术语归一化：`d_model`/`dmodel`/“模型维度”同指一量；`P_drop` 即 dropout 概率；`ε_ls` 即标签平滑系数。缩写已并入主条目。

## 四、证据与边界

- 未报告：论文未在正文集中给出 EN-DE 训练数据的精确句对数量（仅 WMT 标准语料，约 4.5M 为通用口径，此处标 medium）。
- 无法判断：位置编码“可外推到更长序列”为作者论断，本演示未独立复现，仅如实转述（§3.5 p.6）。
- 材料冲突：无。
- 机器可判定字段：标题、章节结构、超参数数值、锚点页码存在性。
- 必须人工确认字段：结论性概括是否忠实、局限归纳、术语归一化。

## 五、变更记录

- step 1：下载 PDF 并 pdftotext 抽取（40,074 字符，15 页）。
- step 2：`extract_structure.py` 生成章节骨架，人工核对修正（去表数据伪标题，补 §3.5）。
- step 3：逐章抽取并字段化，锚点经页码映射核对。
- step 4：自检四问通过；标注未报告/无法判断项。

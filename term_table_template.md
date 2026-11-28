# 术语表格式与锁定/回填规则

## 1. 术语表格式

用 Markdown 表维护，也可用 JSON（脚本 `verify_translation.py` 读取 JSON 版本）。字段：

| id | source_term | target_term | domain | first_locator | aliases | status |
|----|-------------|-------------|--------|---------------|---------|--------|

- `id`：唯一编号（`T01`, `T02`, …）。
- `source_term`：源语言术语（原文写法，含大小写/连字符）。
- `target_term`：**锁定译名**（唯一，全篇一致）。
- `domain`：领域标签（如 `材料`、`生物`、`统计`、`化学`）。
- `first_locator`：首次出现位置（页码/节/段号），用于回查。
- `aliases`：别名/缩写/变体（如 `GCN = graph convolutional network`；复数、大小写变体都归到同一 `id`）。
- `status`：`locked`（已锁定，不得改）/ `covered`（用户提供并被接管）/ `new`（翻译中新增）。

### 示例

| id | source_term | target_term | domain | first_locator | aliases | status |
|----|-------------|-------------|--------|---------------|---------|--------|
| T01 | metal ion affinity | 金属离子亲和力 | 化学 | §2.1, P2.1.2 | MIA | locked |
| T02 | Gibbs free energy | 吉布斯自由能 | 化学 | §1, P1.3 | ΔG, Gibbs energy | locked |
| T03 | chelation | 螯合 | 化学 | §2.1, P2.1.1 | chelate (v.) | locked |

## 2. 锁定规则（硬约束）
1. 一个 `source_term`（含其别名/变体）**只对应一个** `target_term`。
2. 锁定后，正文、标题、摘要、图注、结论中该术语一律用 `target_term`，不得出现第二种译名。
3. 若原文同一词在不同语境确需不同译法（罕见），必须登记为新条目并写清语境条件，不得静默混用。

## 3. 抽取优先级
按以下顺序抽取，避免遗漏：
1. 标题与关键词中的术语。
2. 摘要中的术语。
3. 正文各节首段与图注中的高频名词短语。
4. 缩写/符号的首次定义处（如 `GCN`、`ΔG`）。

## 4. 回填规则
翻译完成后执行"全篇回填"：
1. 扫描全文译文，找出每个 `source_term` 实际被翻译成的所有形式。
2. 若某术语出现多种译名，统一为 `target_term`（保留首次出现处可加英文原文，如"金属离子亲和力（metal ion affinity, MIA）"）。
3. 把不一致处记录到输出的 `changes` 字段：`{term_id, before, after, locator}`。
4. 回填只改译名，不改变句义、不改变数字/单位/公式/文献编号。

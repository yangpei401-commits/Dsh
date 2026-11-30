# 最新本地验证记录

日期：2026-11-30。对象：当前 `submission/`（19 个文件，126451 字节）。本记录只包含实际执行的检查，不涉及新的正式评测提交。

| 检查 | 实测结果 |
|---|---|
| Python 脚本编译 | 通过 |
| 离线自测 | 18/18 通过，退出码 0 |
| mock 契约检查 | `passed`，`status_consistent=true` |
| mock 锚点校验 | L1=100.0%，L2=100.0% |
| 空 `knowledge_points` | 退出码 0，L1/L2/L3/supporting anchors 均为 `N/A`，无零除错误 |
| 综合结论源锚点 | `supporting_anchors` 2/2 通过，汇总 100.0% |
| `templates/result.json` | JSON 合法 |
| SKILL frontmatter | `name=paper-structured-notes`，description 230 字符 |
| 文件限制 | 19 个文件，126451 字节，无符号链接，无单文件超过 500KB |
| `demo/reproduce.sh` | `bash -n` 语法检查通过 |

## 未执行项

- 未提交新的正式评测；正式分数仍为 attempt 127237 的 80.67 分。
- 未执行真实中文论文、双栏或扫描件端到端测试。
- 未重新下载 Attention/LIGO 论文，因此本轮未复跑这两篇的完整回归。

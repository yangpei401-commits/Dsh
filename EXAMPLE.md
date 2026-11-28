# 最小调用示例（示意）

> 以下为**示意示例**，用于说明接口与完整流程；其中的英文段落与术语表均为示例数据，
> 不是任何正式测试案例或预置答案。正式案例由平台提供，运行时按相同流程处理。

## 1. 输入
- 源语言：en；目标语言：zh。
- 材料（示例原文，单段）：

```
Metal ion affinity (MIA) is defined as the negative Gibbs free energy change
(-ΔG) for the gas-phase complexation of a ligand with a metal cation. For
divalent cations such as Ca2+ and Mg2+, MIA values typically exceed those of
monovalent cations (e.g., Na+, K+) because of stronger electrostatic
interactions; however, this trend is not observed when the ligand cannot adopt
a chelating conformation [1]. The binding energy was computed as
ΔG = G(ML) - G(M) - G(L) at 298 K using B3LYP/6-31+G(d), which may
underestimate dispersion contributions by approximately 2-3 kcal/mol.
```

## 2. 调用方式
```
# Phase 1: 建立术语表 term_table.json
# Phase 3: 逐段翻译（保护层遮蔽 → 译后回填）
# Phase 4: 自检
python3 verify_translation.py --source src.txt --target tgt.txt \
    --terms term_table.json --out report.json
```

## 3. 术语表（节选，示例）
| id | source_term | target_term | domain | status |
|----|-------------|-------------|--------|--------|
| T01 | metal ion affinity | 金属离子亲和力 | 化学 | locked |
| T02 | Gibbs free energy | 吉布斯自由能 | 化学 | locked |
| T03 | chelating | 螯合 | 化学 | locked |
| T04 | divalent cation | 二价阳离子 | 化学 | locked |
| T05 | monovalent cation | 一价阳离子 | 化学 | locked |

## 4. 逐段双语对齐（示例，单段）
```json
{
  "para_id": "P1.1",
  "source_locator": {"page": 1, "section": "intro", "paragraph": 1},
  "cross": "none",
  "source_text": "Metal ion affinity (MIA) is defined as ... approximately 2-3 kcal/mol.",
  "translation": "金属离子亲和力（metal ion affinity, MIA）定义为配体与金属阳离子在气相络合过程中吉布斯自由能变化的负值（-ΔG）。对于 Ca2+、Mg2+ 等二价阳离子，其 MIA 值通常高于 Na+、K+ 等一价阳离子，这是因为静电相互作用更强；然而，当配体无法采取螯合构象时，并未观察到该趋势 [1]。结合能按 ΔG = G(ML) - G(M) - G(L) 在 298 K 下用 B3LYP/6-31+G(d) 计算，该方法可能低估色散贡献约 2-3 kcal/mol。",
  "confidence": "confirmed",
  "basis": "术语按 T01-T05；ΔG 公式与 [1]、298 K、2-3 kcal/mol 原样保留；'not observed'→'未观察到' 保留否定；'however'→'然而' 保留转折；'may'→'可能'、'approximately'→'约' 保留限定。",
  "uncertain_items": []
}
```

## 5. 自检报告（示意）
```json
{
  "numbers": {"status": "pass", "missing_numbers": [], "unit_exprs_missing": []},
  "citations": {"status": "pass", "missing_citations": []},
  "terms": {"status": "pass", "problem_terms": []},
  "paragraphs": {"status": "pass", "source_paragraphs": 1, "target_paragraphs": 1, "match": true},
  "negation": {"status": "pass", "total_diff": 0}
}
```

## 6. result.json（示意节选）
```json
{
  "case_id": "example-000",
  "status": "success",
  "status_reason": "单段示例翻译完成，自检全部通过。",
  "source_language": "en",
  "target_language": "zh",
  "bilingual": ["...见上..."],
  "term_table": ["...见上..."],
  "segmentation": [{"para_id": "P1.1", "source_locator": {"page": 1}, "cross": "none"}],
  "self_check_report": ["...见上..."],
  "uncertainty": [],
  "changes": [],
  "evidence": {"page": 1, "section": "intro", "paragraph": 1}
}
```

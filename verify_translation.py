#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
确定性译文校验脚本（仅标准库，无第三方依赖）。

用途：翻译完成后对"术语稳、段落全、关系准、可核验"做初筛，
输出 JSON 报告，供人工清单做最终确认。

用法：
    python3 verify_translation.py --source 原文.txt --target 译文.txt \
        [--terms terms.json] [--out report.json]

    --source  源语言文本文件（UTF-8）
    --target  目标语言文本文件（UTF-8）
    --terms   术语表 JSON（可选）：[{"source_term":"...","target_term":"..."}, ...]
    --out     输出报告路径（可选，默认打印到 stdout）

术语表 JSON 也可直接内联到脚本顶部 TERMS 列表，便于快速验证。
"""
import argparse
import json
import re
import sys


# ---------- 抽取规则 ----------

NUMBER_RE = re.compile(
    r"\b\d{1,3}(?:,\d{3})+(?:\.\d+)?\b"      # 1,234 / 12,345.67
    r"|\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b"    # 12.5 / 1e-4 / 0.3
)

UNIT_RE = re.compile(
    r"\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\s*"
    r"(?:mmol/L|μmol/L|nmol/L|mg/dL|mg/ml|kg/m³|g/mL|"
    r"°C|°F|K\b|nm|μm|mm|cm|m\b|eV|meV|kJ/mol|kcal/mol|"
    r"Pa|kPa|MPa|GPa|Hz|kHz|MHz|GHz|s\b|ms\b|min\b|h\b|"
    r"%|‰|ppm|ppb|mol/L|M\b|mM\b|μM\b|nM\b|pM\b)"
)

CITATION_BRACKET_RE = re.compile(r"\[\d+(?:\s*[,\-–]\s*\d+)*\]")
CITATION_ETAL_RE = re.compile(r"\([A-Z][A-Za-z\-]+(?:\s+et\s+al\.?)?,?\s+\d{4}[a-z]?\)")
CITATION_AND_RE = re.compile(r"\([A-Z][A-Za-z\-]+\s+(?:and|&)\s+[A-Z][A-Za-z\-]+,?\s+\d{4}\)")

NEGATION_EN = re.compile(
    r"\b(not|no|never|without|neither|nor|cannot|can\s*not|absent|unable|"
    r"non(?:[-\s])?|im(?:possible)?|un(?:likely)?)\b",
    re.IGNORECASE,
)
NEGATION_ZH = re.compile(r"(不|无|未|非|没有|从未|无法|未能|缺少|缺失|不能|不会|不可|未观察到|未见)")

QUALIFIER_EN = re.compile(r"\b(may|might|could|can|typically|usually|often|likely|possibly|perhaps|only|almost|approximately|about)\b", re.IGNORECASE)
QUALIFIER_ZH = re.compile(r"(可能|或许|通常|往往|往往|一般|大概|约|近似|仅|只|几乎|或可|能够|可以)")


def _norm_num(s: str) -> str:
    return s.replace(",", "").strip()


def check_numbers(source: str, target: str):
    src = [_norm_num(m) for m in NUMBER_RE.findall(source)]
    tgt = [_norm_num(m) for m in NUMBER_RE.findall(target)]
    tgt_set = set(tgt)
    missing = sorted({n for n in src if n not in tgt_set})
    units_src = UNIT_RE.findall(source)
    units_tgt = UNIT_RE.findall(target)
    units_missing = sorted(set(units_src) - set(units_tgt))
    return {
        "source_count": len(src),
        "target_count": len(tgt),
        "missing_numbers": missing,
        "unit_exprs_missing": units_missing,
        "status": "pass" if not missing else "fail",
    }


def check_citations(source: str, target: str):
    def collect(s):
        return (CITATION_BRACKET_RE.findall(s)
                + CITATION_ETAL_RE.findall(s)
                + CITATION_AND_RE.findall(s))
    src = collect(source)
    tgt = collect(target)
    missing = sorted(set(src) - set(tgt))
    return {
        "source_count": len(src),
        "target_count": len(tgt),
        "missing_citations": missing,
        "status": "pass" if not missing else "fail",
    }


def check_terms(source: str, target: str, terms):
    if not terms:
        return {"status": "n/a", "note": "未提供术语表"}
    src_low = source.lower()
    tgt_low = target.lower()
    rows = []
    for t in terms:
        st = t.get("source_term", "")
        tt = t.get("target_term", "")
        if not st:
            continue
        src_count = src_low.count(st.lower())
        tgt_count = tgt_low.count(tt.lower()) if tt else 0
        # 源词是否仍以原文形式残留在译文中（未翻译）
        leftover = st.lower() in tgt_low
        rows.append({
            "source_term": st,
            "target_term": tt,
            "source_occurrences": src_count,
            "target_occurrences": tgt_count,
            # 源词仍以原文形式残留：可能是"首现双语标注"（合法），仅作信息提示
            "source_term_left_untranslated": leftover,
        })
    # 真正的问题：源词出现但锁定译名从未出现（漏译或术语漂移）。
    # "源词残留但译名也在"属于合法首现双语标注，不判为问题。
    problems = [r for r in rows if r["source_occurrences"] > 0 and r["target_occurrences"] == 0]
    return {
        "checked_terms": len(rows),
        "problem_terms": problems,
        "rows": rows,
        "status": "pass" if not problems else "fail",
    }


def check_paragraphs(source: str, target: str):
    def paras(s):
        # 按空行分段；若无空行，把整个文本视为 1 段（单换行是折行，不是分段）。
        # 真实分段以 segmentation_rules.md 的段 ID 为准，此处仅做粗粒度段数核对。
        parts = re.split(r"\n\s*\n", s.strip())
        parts = [p.strip() for p in parts if p.strip()]
        return parts
    sp, tp = paras(source), paras(target)
    return {
        "source_paragraphs": len(sp),
        "target_paragraphs": len(tp),
        "match": len(sp) == len(tp),
        "status": "pass" if len(sp) == len(tp) else "fail",
    }


def check_negation(source: str, target: str):
    def count(s):
        return {
            "en": len(NEGATION_EN.findall(s)),
            "zh": len(NEGATION_ZH.findall(s)),
        }
    c_src = count(source)
    c_tgt = count(target)
    # 源端英文否定 + 目标端中文否定应大致对应（允许语言差异，故只做记录+软告警）
    src_neg = c_src["en"] + c_src["zh"]
    tgt_neg = c_tgt["en"] + c_tgt["zh"]
    diff = src_neg - tgt_neg
    return {
        "source_negation": c_src,
        "target_negation": c_tgt,
        "total_diff": diff,
        "status": "pass" if abs(diff) <= 1 else "warn",
    }


def main():
    ap = argparse.ArgumentParser(description="确定性译文校验")
    ap.add_argument("--source", required=True)
    ap.add_argument("--target", required=True)
    ap.add_argument("--terms", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    source = open(args.source, encoding="utf-8").read()
    target = open(args.target, encoding="utf-8").read()
    terms = []
    if args.terms:
        terms = json.load(open(args.terms, encoding="utf-8"))

    report = {
        "numbers": check_numbers(source, target),
        "citations": check_citations(source, target),
        "terms": check_terms(source, target, terms),
        "paragraphs": check_paragraphs(source, target),
        "negation": check_negation(source, target),
    }
    report["summary"] = {
        k: v.get("status") for k, v in report.items()
    }

    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        open(args.out, "w", encoding="utf-8").write(text)
        print(f"report written to {args.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()

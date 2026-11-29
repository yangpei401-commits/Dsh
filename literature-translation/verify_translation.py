#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
确定性译文校验脚本（仅标准库，无第三方依赖）。

用途：翻译完成后对「术语稳、段落全、关系准、可核验」做初筛，输出 JSON 报告与
可量化指标（术语一致率、段落完整率、数字/引用保持率、关系得分、综合质量分），
供人工清单做最终确认，也可作为「Skill 相对基础 Agent 的增量」的量化证据。

用法：
    python3 verify_translation.py --source 原文.txt --target 译文.txt \
        [--terms terms.json] [--segments segments.json] [--out report.json]

    --source    源语言文本（UTF-8）
    --target    目标语言文本（UTF-8）
    --terms     术语表 JSON（可选）：
                  [{"id":"T01","source_term":"...","target_term":"...",
                    "target_variants":["另一译名", ...]}, ...]
                target_variants 用于检测「同一源词被译成多种译名」的漂移。
    --segments  分段清单 JSON（可选，prepare_case.py 产出）：
                  [{"para_id":"P1.1","source_text":"...","translation":"..."}, ...]
                提供时做段落 ID 级完整性与对齐检查。
    --out       报告输出路径（可选；缺省打印到 stdout）

兼容性：不传 --segments 时按空行分段做粗粒度段数核对（与旧版一致）。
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

QUALIFIER_EN = re.compile(
    r"\b(may|might|could|can|typically|usually|often|likely|possibly|perhaps|"
    r"only|almost|approximately|about)\b",
    re.IGNORECASE,
)
QUALIFIER_ZH = re.compile(r"(可能|或许|通常|往往|一般|大概|约|近似|仅|只|几乎|或可|能够|可以)")

CAUSAL_EN = re.compile(
    r"\b(because|therefore|thus|hence|consequently|however|although|though|"
    r"whereas|in contrast|nevertheless|moreover|furthermore)\b",
    re.IGNORECASE,
)
CAUSAL_ZH = re.compile(r"(因为|由于|因此|所以|从而|然而|但是|尽管|虽然|相反|此外|而且|不过)")

# 章节标题识别（Markdown 标题、编号标题、常见章节名）
SECTION_HEADING_RE = re.compile(
    r"^\s*(?:#{1,6}\s+\S.*"
    r"|\d+(?:\.\d+)*\.?\s+[A-Z\u4e00-\u9fff][^\n]{1,60}"
    r"|(?:Abstract|Introduction|Background|Related\s+Work|Methods?|Materials?\s+and\s+Methods|"
    r"Results?|Discussion|Conclusions?|References|Acknowledg\w*|Appendix|"
    r"摘要|引言|前言|相关工作|方法|材料与方法|结果|讨论|结论|参考文献|致谢|附录)\s*)$",
    re.IGNORECASE,
)


def _norm_num(s: str) -> str:
    return s.replace(",", "").strip()


def _rate(kept: int, total: int) -> float:
    if total <= 0:
        return 1.0
    return round(kept / total, 4)


def split_sections(text: str):
    """按章节标题切分文本；无标题时整篇作为唯一章节。返回 [(heading, body), ...]。"""
    lines = text.splitlines()
    sections, cur_head, cur_body = [], "", []
    for ln in lines:
        if SECTION_HEADING_RE.match(ln) and ln.strip():
            if cur_head or any(x.strip() for x in cur_body):
                sections.append((cur_head, "\n".join(cur_body)))
            cur_head, cur_body = ln.strip(), []
        else:
            cur_body.append(ln)
    if cur_head or any(x.strip() for x in cur_body):
        sections.append((cur_head, "\n".join(cur_body)))
    return sections or [("", text)]


def check_numbers(source: str, target: str):
    src = [_norm_num(m) for m in NUMBER_RE.findall(source)]
    tgt = [_norm_num(m) for m in NUMBER_RE.findall(target)]
    tgt_set = set(tgt)
    missing = sorted({n for n in src if n not in tgt_set})
    units_src = UNIT_RE.findall(source)
    units_tgt = UNIT_RE.findall(target)
    units_missing = sorted(set(units_src) - set(units_tgt))
    kept = len(src) - len([n for n in src if n not in tgt_set])
    return {
        "source_count": len(src),
        "target_count": len(tgt),
        "missing_numbers": missing,
        "unit_exprs_missing": units_missing,
        "preservation_rate": _rate(kept, len(src)),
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
    kept = len(src) - len([c for c in src if c not in set(tgt)])
    return {
        "source_count": len(src),
        "target_count": len(tgt),
        "missing_citations": missing,
        "preservation_rate": _rate(kept, len(src)),
        "status": "pass" if not missing else "fail",
    }


def check_terms(source: str, target: str, terms):
    """全篇术语检查 + 分区检查 + 漂移检测。"""
    if not terms:
        return {"status": "n/a", "note": "未提供术语表", "rows": [], "checked_terms": 0}

    src_low, tgt_low = source.lower(), target.lower()
    rows = []
    for t in terms:
        st = (t.get("source_term") or "").strip()
        tt = (t.get("target_term") or "").strip()
        if not st:
            continue
        src_count = src_low.count(st.lower())
        tgt_count = tgt_low.count(tt.lower()) if tt else 0
        leftover = st.lower() in tgt_low

        # 漂移：同一源词在译文中出现多种译名（显式 variants 或 target_variants）
        variants = [tt] + [v for v in (t.get("target_variants") or []) if v and v != tt]
        seen = [v for v in variants if v.lower() in tgt_low]

        rows.append({
            "id": t.get("id", ""),
            "source_term": st,
            "target_term": tt,
            "source_occurrences": src_count,
            "target_occurrences": tgt_count,
            "source_term_left_untranslated": leftover,
            "variants_seen": seen,
            "drift": len(seen) > 1,
        })

    problems = [r for r in rows if r["source_occurrences"] > 0 and r["target_occurrences"] == 0]
    drifts = [r for r in rows if r["drift"]]
    checked = [r for r in rows if r["source_occurrences"] > 0]
    ok = [r for r in checked if r["target_occurrences"] > 0 and not r["drift"]]

    # 分区检查：章节数一致时逐节比对；否则跳过并说明
    sec_note, sec_miss = "", []
    src_secs, tgt_secs = split_sections(source), split_sections(target)
    if len(src_secs) == len(tgt_secs) and len(src_secs) > 1:
        for i, ((sh, sb), (th, tb)) in enumerate(zip(src_secs, tgt_secs)):
            sb_low, tb_low = sb.lower(), tb.lower()
            for t in terms:
                st = (t.get("source_term") or "").strip()
                tt = (t.get("target_term") or "").strip()
                if not st or not tt:
                    continue
                if st.lower() in sb_low and tt.lower() not in tb_low:
                    sec_miss.append({"section": sh or f"#{i+1}",
                                     "term_id": t.get("id", ""), "source_term": st})
    else:
        sec_note = f"章节数不一致({len(src_secs)} vs {len(tgt_secs)})，跳过分区检查"

    return {
        "checked_terms": len(rows),
        "problem_terms": problems,
        "drift_terms": drifts,
        "section_misses": sec_miss,
        "section_note": sec_note,
        "consistency_rate": _rate(len(ok), len(checked)),
        "rows": rows,
        "status": "pass" if not problems and not drifts and not sec_miss else "fail",
    }


def check_paragraphs(source: str, target: str, segments=None):
    """段落完整性：有 segments 时按段 ID 查未译；否则按空行段数核对。"""
    if segments:
        total = len(segments)
        done = [s for s in segments if (s.get("translation") or "").strip()]
        missing_ids = [s.get("para_id") for s in segments if not (s.get("translation") or "").strip()]
        return {
            "mode": "segment_ids",
            "segment_total": total,
            "segment_translated": len(done),
            "missing_ids": missing_ids,
            "completeness_rate": _rate(len(done), total),
            "match": len(done) == total,
            "status": "pass" if len(done) == total and total > 0 else "fail",
        }

    def paras(s):
        parts = re.split(r"\n\s*\n", s.strip())
        return [p.strip() for p in parts if p.strip()]

    sp, tp = paras(source), paras(target)
    return {
        "mode": "blank_line",
        "source_paragraphs": len(sp),
        "target_paragraphs": len(tp),
        "match": len(sp) == len(tp),
        "completeness_rate": 1.0 if len(sp) == len(tp) else round(min(len(tp), len(sp)) / max(1, len(sp)), 4),
        "status": "pass" if len(sp) == len(tp) else "fail",
    }


def check_relations(source: str, target: str):
    """否定/限定/因果让步三类关系的数量对照。"""
    def cnt(pat_en, pat_zh, s):
        return len(pat_en.findall(s)) + len(pat_zh.findall(s))

    src_neg = cnt(NEGATION_EN, NEGATION_ZH, source)
    tgt_neg = cnt(NEGATION_EN, NEGATION_ZH, target)
    src_q = cnt(QUALIFIER_EN, QUALIFIER_ZH, source)
    tgt_q = cnt(QUALIFIER_EN, QUALIFIER_ZH, target)
    src_c = cnt(CAUSAL_EN, CAUSAL_ZH, source)
    tgt_c = cnt(CAUSAL_EN, CAUSAL_ZH, target)

    diffs = {"negation": src_neg - tgt_neg, "qualifier": src_q - tgt_q, "causal": src_c - tgt_c}
    # 关系得分：三类偏差的归一化惩罚
    penalties = []
    for k, (s, t) in {"negation": (src_neg, tgt_neg),
                      "qualifier": (src_q, tgt_q),
                      "causal": (src_c, tgt_c)}.items():
        penalties.append(min(1.0, abs(s - t) / max(1, s)))
    relation_score = round(max(0.0, 1.0 - sum(penalties) / len(penalties)), 4)

    return {
        "source": {"negation": src_neg, "qualifier": src_q, "causal": src_c},
        "target": {"negation": tgt_neg, "qualifier": tgt_q, "causal": tgt_c},
        "diffs": diffs,
        "relation_score": relation_score,
        "status": "pass" if abs(diffs["negation"]) <= 1 else "warn",
    }


def compute_metrics(report: dict) -> dict:
    term_rate = report.get("terms", {}).get("consistency_rate", 1.0) if isinstance(report.get("terms"), dict) else 1.0
    para_rate = report.get("paragraphs", {}).get("completeness_rate", 1.0) if isinstance(report.get("paragraphs"), dict) else 1.0
    num_rate = report.get("numbers", {}).get("preservation_rate", 1.0) if isinstance(report.get("numbers"), dict) else 1.0
    cite_rate = report.get("citations", {}).get("preservation_rate", 1.0) if isinstance(report.get("citations"), dict) else 1.0
    rel_score = report.get("relations", {}).get("relation_score", 1.0) if isinstance(report.get("relations"), dict) else 1.0

    weights = {"term": 0.35, "paragraph": 0.25, "number": 0.20, "citation": 0.10, "relation": 0.10}
    quality = (term_rate * weights["term"] + para_rate * weights["paragraph"]
               + num_rate * weights["number"] + cite_rate * weights["citation"]
               + rel_score * weights["relation"])
    return {
        "term_consistency_rate": term_rate,
        "paragraph_completeness_rate": para_rate,
        "number_preservation_rate": num_rate,
        "citation_preservation_rate": cite_rate,
        "relation_score": rel_score,
        "quality_score": round(quality * 100, 2),
        "weights": weights,
    }


def main():
    ap = argparse.ArgumentParser(description="确定性译文校验（含可量化指标）")
    ap.add_argument("--source", required=True)
    ap.add_argument("--target", required=True)
    ap.add_argument("--terms", default=None)
    ap.add_argument("--segments", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    source = open(args.source, encoding="utf-8").read()
    target = open(args.target, encoding="utf-8").read()
    terms = json.load(open(args.terms, encoding="utf-8")) if args.terms else []
    segments = json.load(open(args.segments, encoding="utf-8")) if args.segments else None

    report = {
        "numbers": check_numbers(source, target),
        "citations": check_citations(source, target),
        "terms": check_terms(source, target, terms),
        "paragraphs": check_paragraphs(source, target, segments),
        "relations": check_relations(source, target),
    }
    report["metrics"] = compute_metrics(report)
    report["summary"] = {k: (v.get("status") if isinstance(v, dict) else None)
                         for k, v in report.items() if k != "metrics"}

    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        open(args.out, "w", encoding="utf-8").write(text)
        print(f"report written to {args.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()

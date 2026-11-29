#!/usr/bin/env python3
"""计算结构化笔记的机器可复核指标（不是官方评分，不替代人工评审）。

用法:
  python3 demo/evaluate_notes.py result.json paper.txt [--case case.json] [--base base.json]

无 --base 时只评估单方，不构成对照实验；有 --base 时输出同口径差值。
"""
import argparse
import json
import os
import re
import sys
import unicodedata

# 兼容本地 challenge 布局（../submission/scripts）与 GitHub 仓库根布局（../scripts）
_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS = next(p for p in [os.path.join(_HERE, "..", "submission", "scripts"),
                            os.path.join(_HERE, "..", "scripts")] if os.path.isdir(p))
sys.path.insert(0, _SCRIPTS)
import verify_anchors as V  # noqa: E402

CORE_FIELDS = ["research_question", "objects_data", "methods", "key_findings",
               "conclusions", "limitations", "preconditions_scope"]


def nonempty(v):
    return v is not None and v != "" and v != [] and v != {}


def norm(s):
    s = unicodedata.normalize("NFKC", s or "")
    return re.sub(r"[\s\W]", "", s.lower())


def rate(passed, total):
    return round(passed / total, 4) if total else None


def contract_fields(case):
    if not case:
        return []
    c = case.get("output_contract", [])
    if isinstance(c, list):
        return c
    if isinstance(c, dict):
        return c.get("required") or list(c.get("properties", {}).keys())
    return []


def evaluate(result_path, paper_path, case_path=None):
    r = json.load(open(result_path, encoding="utf-8"))
    text = open(paper_path, encoding="utf-8").read()
    card = r.get("paper_card", {})
    sk = card.get("section_skeleton", [])
    figs = card.get("figure_table_index", [])
    kps = r.get("knowledge_points", [])
    pages = len(text.split("\f"))
    l1 = l2 = l3 = l1r = l3r = 0
    for kp in kps:
        a = kp.get("anchor", "")
        s1 = V.validate_anchor_existence(a, sk, pages, figs)["status"]
        l1 += s1 == "passed"
        l1r += s1 == "needs_review"
        at = V.get_anchor_text(a, text, sk)
        if kp.get("quote"):
            l2 += V.validate_quote_consistency(kp["quote"], at, kp.get("content", ""))["status"] == "passed"
        s3 = V.validate_semantic_relevance(kp.get("content", ""), at)["status"]
        l3 += s3 == "passed"
        l3r += s3 == "needs_review"
    core_filled = sum(nonempty(card.get(f)) for f in CORE_FIELDS)
    contents = [norm(k.get("content", "")) for k in kps]
    duplicate = len(contents) - len(set(contents))
    case = json.load(open(case_path, encoding="utf-8")) if case_path else None
    fields = contract_fields(case)
    missing = [f for f in fields if f not in r]
    return {
        "case_id": r.get("case_id"),
        "status": r.get("status"),
        "knowledge_points": len(kps),
        "core_field_coverage": rate(core_filled, len(CORE_FIELDS)),
        "anchor_l1_pass_rate": rate(l1, len(kps)),
        "anchor_l2_pass_rate": rate(l2, sum(bool(k.get("quote")) for k in kps)),
        "anchor_l3_pass_rate": rate(l3, len(kps)),
        "l1_needs_review": l1r,
        "l3_needs_review": l3r,
        "literal_duplicate_rate": rate(duplicate, len(kps)),
        "contract_field_coverage": rate(len(fields) - len(missing), len(fields)) if case_path else None,
        "contract_missing_fields": missing if case_path else None,
        "has_sources": nonempty(r.get("sources")),
        "has_uncertainty": "uncertainty" in r,
        "has_change_log": nonempty(r.get("change_log")),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("result")
    p.add_argument("paper")
    p.add_argument("--case")
    p.add_argument("--base")
    a = p.parse_args()
    skill = evaluate(a.result, a.paper, a.case)
    out = {"skill": skill,
           "note": "机器可复核指标，不等同官方评分；无 --base 时不构成对照实验"}
    if a.base:
        base = evaluate(a.base, a.paper, a.case)
        out["base"] = base
        out["delta"] = {k: round(skill[k] - base[k], 4)
                        for k in ["core_field_coverage", "anchor_l1_pass_rate", "anchor_l2_pass_rate"]
                        if skill[k] is not None and base[k] is not None}
    json.dump(out, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()

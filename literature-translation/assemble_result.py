#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
assemble_result.py — 合并译文、跑确定性校验、写出契约化的 result.json。

工作流定位：prepare_case.py 之后，Agent 已把每段译文写入
    <work>/segments.json 的 translation/confidence/basis 字段
（或单独的 <work>/translations.json：{para_id: {translation, confidence, basis}}）。
本脚本把两者合并、调用 verify_translation 生成自检报告与量化指标，
并按 output_schema.md 组装 /app/output/result.json。

用法：
    python3 assemble_result.py [--work-dir /app/work] [--out /app/output/result.json]
    python3 assemble_result.py --work-dir work --out output/result.json --status partial

要点：
- 保留 case_meta.json 里的 case_id 与 output_contract；output_contract 要求的字段
  从 <work>/output_fields.json 读取（Agent 填写），本脚本只负责透传，不改写。
- status 自动推断：全部段落已译 → success；部分 → partial；全部未译 → cannot_determine；
  显式 --status 可覆盖。
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify_translation as vt  # noqa: E402


def load(path, default):
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def merge_translations(segments, translations):
    """把 translations.json 合入 segments（不覆盖已填的 non-empty translation）。"""
    by_id = {s.get("para_id"): s for s in segments}
    for pid, tr in (translations or {}).items():
        s = by_id.get(pid)
        if not s:
            continue
        if not (s.get("translation") or "").strip():
            s["translation"] = tr.get("translation", "")
            s["confidence"] = tr.get("confidence", s.get("confidence", "inferred"))
            s["basis"] = tr.get("basis", s.get("basis", ""))
            if tr.get("uncertain_items"):
                s["uncertain_items"] = tr["uncertain_items"]
    return segments


def infer_status(segments, report=None, override=None):
    """推断 status：自检有 fail 时不得判 success（先修正再输出）。"""
    if override:
        return override
    total = len(segments)
    done = sum(1 for s in segments if (s.get("translation") or "").strip())
    if total == 0:
        return "cannot_determine"
    if done == 0:
        return "cannot_determine"
    if done < total:
        return "partial"
    if any(s.get("confidence") == "cannot_determine" for s in segments):
        return "partial"
    if report:
        failed = [k for k, v in report.get("summary", {}).items() if v == "fail"]
        if failed:
            return "partial"
    return "success"


def main():
    ap = argparse.ArgumentParser(description="组装 result.json（含校验与量化指标）")
    ap.add_argument("--work-dir", default="/app/work")
    ap.add_argument("--out", default="/app/output/result.json")
    ap.add_argument("--status", default=None)
    args = ap.parse_args()

    meta = load(os.path.join(args.work_dir, "case_meta.json"), {})
    segments = load(os.path.join(args.work_dir, "segments.json"), [])
    terms = load(os.path.join(args.work_dir, "term_table.json"), [])
    translations = load(os.path.join(args.work_dir, "translations.json"), {})
    output_fields = load(os.path.join(args.work_dir, "output_fields.json"), {})
    changes = load(os.path.join(args.work_dir, "changes.json"), [])

    if not segments:
        print("[error] segments.json 缺失或为空；请先运行 prepare_case.py", file=sys.stderr)
        return 2

    segments = merge_translations(segments, translations)

    src_text = "\n\n".join((s.get("source_text") or "").strip() for s in segments)
    tgt_text = "\n\n".join((s.get("translation") or "").strip() for s in segments)

    # 确定性校验（传入 segments 做段 ID 级完整性）
    report = {
        "numbers": vt.check_numbers(src_text, tgt_text),
        "citations": vt.check_citations(src_text, tgt_text),
        "terms": vt.check_terms(src_text, tgt_text, terms),
        "paragraphs": vt.check_paragraphs(src_text, tgt_text, segments),
        "relations": vt.check_relations(src_text, tgt_text),
    }
    report["metrics"] = vt.compute_metrics(report)
    report["summary"] = {k: (v.get("status") if isinstance(v, dict) else None)
                         for k, v in report.items() if k != "metrics"}

    status = infer_status(segments, report, args.status)
    missing_para = [s["para_id"] for s in segments if not (s.get("translation") or "").strip()]
    failed_checks = [k for k, v in report["summary"].items() if v == "fail"]

    bilingual = [{
        "para_id": s.get("para_id"),
        "source_locator": s.get("locator", {}),
        "cross": s.get("cross", "none"),
        "source_text": s.get("source_text", ""),
        "translation": s.get("translation", ""),
        "confidence": s.get("confidence", "pending"),
        "basis": s.get("basis", ""),
        "uncertain_items": s.get("uncertain_items", []),
    } for s in segments]

    uncertainty = [
        {"para_id": s["para_id"], "items": s.get("uncertain_items", [])}
        for s in segments
        if s.get("uncertain_items") or s.get("confidence") in ("uncertain", "cannot_determine")
    ]

    result = {
        "case_id": meta.get("case_id", "unknown"),
        "status": status,
        "status_reason": (
            f"共 {len(segments)} 段，已译 {len(segments) - len(missing_para)} 段；"
            + (f"未译段落：{missing_para}。" if missing_para else "")
            + (f"自检未通过项：{failed_checks}，需修正后重跑。" if failed_checks else "自检全部通过。")
        ),
        "source_language": meta.get("source_language", "en"),
        "target_language": meta.get("target_language", "zh"),
        "source_material": {
            "path": meta.get("source_path"),
            "layout": meta.get("layout", "unknown"),
            "parsed_by": "prepare_case.py",
            "segments": len(segments),
        },
        "result": output_fields,
        "bilingual": bilingual,
        "term_table": terms,
        "segmentation": [{"para_id": s["para_id"], "source_locator": s.get("locator", {}),
                          "cross": s.get("cross", "none"), "kind": s.get("kind", "paragraph")}
                         for s in segments],
        "self_check_report": report,
        "uncertainty": uncertainty,
        "changes": changes,
        "evidence": {
            "source_path": meta.get("source_path"),
            "total_segments": len(segments),
            "translated_segments": len(segments) - len(missing_para),
            "metrics": report["metrics"],
        },
    }

    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    json.dump(result, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # 自检报告单独落盘，便于复核
    sc_path = os.path.join(args.work_dir, "self_check.json")
    json.dump(report, open(sc_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    print(json.dumps({
        "status": status,
        "case_id": result["case_id"],
        "segments": len(segments),
        "untranslated": missing_para,
        "metrics": report["metrics"],
        "summary": report["summary"],
        "out": os.path.abspath(args.out),
        "self_check": os.path.abspath(sc_path),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

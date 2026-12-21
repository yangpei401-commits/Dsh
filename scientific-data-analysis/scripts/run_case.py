#!/usr/bin/env python3
"""run_case.py — Phase 0/1 bootstrap for one analysis case.

Discovers input files, hashes them, reads case.json/task.md, profiles every
tabular file (CSV/TSV/Excel/SQLite), extracts output_contract fields, and writes:

  <work_dir>/00_inventory.json   machine-readable inventory
  <work_dir>/00_inventory.md     human/agent-readable inventory + checklist
  <work_dir>/result_skeleton.json skeleton showing required fields (NOT a result)
  <output_dir>/run.log           header with dependency versions and bootstrap facts

It never fabricates results: result.json must be written later by the analysis
script via datasteps.write_result_json(...).

Usage
-----
    python /skills/weekly-skill/scripts/run_case.py \
        --input /input --output /app/output --work /app/work

Optional: --case /input/case.json --task /input/task.md
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import datasteps as ds  # noqa: E402

DATA_EXTS = (".csv", ".tsv", ".txt", ".tab", ".data", ".dat", ".xlsx", ".xls",
             ".sqlite", ".sqlite3", ".db", ".json", ".jsonl",
             ".parquet", ".feather", ".ods", ".sav", ".dta")


def _find_first(root, names):
    for name in names:
        p = os.path.join(root, name)
        if os.path.exists(p):
            return p
    # shallow recursive search
    for cur, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", ".git"))
        for n in sorted(files):
            if n.lower() in names:
                return os.path.join(cur, n)
    return None


def _short_sha(s, n=12):
    return (s[:n] + "…") if s and len(s) > n else (s or "")


def bootstrap(input_dir, output_dir=None, work_dir=None, case_path=None, task_path=None):
    """Run the Phase 0/1 bootstrap and return a summary dict."""
    input_dir = os.path.abspath(input_dir)
    if not os.path.isdir(input_dir):
        raise NotADirectoryError(f"input dir not found: {input_dir}")
    work_dir = os.path.abspath(work_dir or os.path.join(os.getcwd(), "work"))
    output_dir = os.path.abspath(output_dir or os.path.join(os.getcwd(), "output"))
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(output_dir, exist_ok=True)

    files = ds.discover_inputs(input_dir)
    case_path = case_path or _find_first(input_dir, ["case.json"])
    task_path = task_path or _find_first(input_dir, ["task.md"])

    case = None
    if case_path and os.path.exists(case_path):
        try:
            case = ds.load_case(case_path)
        except Exception as e:
            print(f"[run_case] warn: could not load case.json: {e}", file=sys.stderr)
    task_text = ""
    if task_path and os.path.exists(task_path):
        with open(task_path, "r", encoding="utf-8-sig", errors="replace") as f:
            task_text = f.read()
    elif case and case.get("task"):
        task_text = str(case["task"])

    case_id = (case.get("case_id") if case else None) or os.path.basename(input_dir.rstrip("/\\")) or "case"
    required = case.get("required_fields", []) if case else []
    contract_source = case.get("contract_source") if case else "none"
    if not required and task_text:
        required = ds.contract_fields_from_text(task_text)
        contract_source = "task_md" if required else "none"
    if not required and case:
        raw = case.get("raw") or {}
        required = ds.output_contract_fields(raw)

    # profile tabular data files
    tables, errors, sentinels = [], [], {}
    for info in files:
        rel = info["path"]
        if os.path.basename(rel).lower() in ("case.json", "task.md"):
            continue
        if info["ext"] not in DATA_EXTS:
            continue
        abs_path = info["abs_path"]
        try:
            data, meta = ds.read_table(abs_path)
            prof = ds.profile_tables(data)
            if isinstance(data, dict):
                for name, prof_one in prof.items():
                    tables.append({"file": rel, "table": name, "shape": prof_one["shape"],
                                   "n_duplicate_rows": prof_one["n_duplicate_rows"],
                                   "columns": prof_one["columns"],
                                   "sentinels": ds.detect_sentinels(data[name])})
            else:
                tables.append({"file": rel, "table": meta.get("table") or meta.get("sheet") or None,
                               "shape": prof["shape"],
                               "n_duplicate_rows": prof["n_duplicate_rows"],
                               "columns": prof["columns"],
                               "sentinels": ds.detect_sentinels(data)})
            if meta.get("warnings"):
                errors.append({"file": rel, "warnings": meta["warnings"]})
        except Exception as e:
            errors.append({"file": rel, "error": f"{type(e).__name__}: {e}"})

    inventory = {
        "input_dir": input_dir,
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "case": {
            "case_id": case_id,
            "case_json": os.path.relpath(case_path, input_dir).replace("\\", "/") if case_path else None,
            "task_md": os.path.relpath(task_path, input_dir).replace("\\", "/") if task_path else None,
            "contract_source": contract_source,
            "required_fields": required,
            "task_excerpt": task_text[:3000],
        },
        "files": [{k: v for k, v in f.items() if k != "preview"} for f in files],
        "tables": tables,
        "errors": errors,
    }
    inv_json = os.path.join(work_dir, "00_inventory.json")
    with open(inv_json, "w", encoding="utf-8") as f:
        json.dump(ds._to_jsonable(inventory), f, ensure_ascii=False, indent=2, allow_nan=False)

    # markdown inventory
    lines = [f"# 00 Inventory — case `{case_id}`", "",
             f"- generated_at: {inventory['generated_at']}",
             f"- input_dir: `{input_dir}`",
             f"- contract_source: `{contract_source}`",
             f"- required_fields ({len(required)}): " + (", ".join(f"`{x}`" for x in required) if required else "_未发现，需人工从 task.md 提取_"),
             "", "## Input files", "",
             "| file | ext | size_bytes | sha256 |", "|---|---|---|---|"]
    for f in files:
        lines.append(f"| `{f['path']}` | {f['ext']} | {f['size_bytes']} | `{_short_sha(f.get('sha256'))}` |")
    lines += ["", "## Tables"]
    if not tables:
        lines.append("_未识别到表格文件（检查扩展名或手工读取）_")
    for t in tables:
        lines += ["", f"### `{t['file']}`" + (f" — table/sheet `{t['table']}`" if t.get("table") else ""),
                  f"- shape: {t['shape']} | duplicate_rows: {t['n_duplicate_rows']}",
                  "", "| column | dtype | kind | missing | unique | likely_numeric_text | examples |",
                  "|---|---|---|---|---|---|---|"]
        for c in t["columns"]:
            ex = ", ".join(str(x)[:24] for x in c["examples"][:3])
            lines.append(f"| `{c['column']}` | {c['dtype']} | {c['kind']} | {c['n_missing']} "
                         f"({c['pct_missing']}%) | {c['n_unique']} | {c['likely_numeric_text']} | {ex} |")
        if t.get("sentinels"):
            lines.append(f"- sentinel candidates (verify before treating as missing): `{t['sentinels']}`")
    if errors:
        lines += ["", "## Read issues"] + [f"- `{e['file']}`: {e.get('error') or e.get('warnings')}" for e in errors]
    lines += ["", "## Output contract checklist (fill after analysis)"]
    if required:
        lines += [f"- [ ] `{f}` — present and non-empty in result.json" for f in required]
    else:
        lines += ["- [ ] 未从 case.json/task.md 解析到 output_contract 字段；请人工阅读 task.md 后列出必需字段并逐项核对"]
    lines += ["", "## Next steps (Phase 2+)", "",
              "1. 核对数据字典/字段语义，确认输出契约字段与检查点。",
              "2. 用 `ds.CleanLedger` 记录每一步清洗（行数变化、规则、被删行索引）。",
              "3. 统计前调用 `ds.check`/假设检验原语（compare_groups、compare_paired、correlation、ols、classification、kmeans）。",
              "4. 图保存时自动写出底层数据 CSV；数字回填报告用 `ds.render_report`。",
              "5. 最后用 `ds.write_result_json(..., provenance=...)` 写 result.json，并用 `ds.check_result_coverage` 自检。",
              "", "> `result_skeleton.json` 只是字段占位，不能作为最终结果提交。"]
    inv_md = os.path.join(work_dir, "00_inventory.md")
    with open(inv_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    # skeleton (explicitly NOT result.json)
    skeleton = {"case_id": case_id, "status": "partial", "main_results": {},
                "evidence": {}, "quality_checks": {}, "uncertainty": {},
                "changes": [], "notes": {"_warning": "skeleton only — replace with a real result.json"}}
    for f in required:
        skeleton.setdefault(f, None)
    with open(os.path.join(work_dir, "result_skeleton.json"), "w", encoding="utf-8") as f:
        json.dump(ds._to_jsonable(skeleton), f, ensure_ascii=False, indent=2, allow_nan=False)

    # run.log header (never overwrite an existing log)
    log_path = os.path.join(output_dir, "run.log")
    if not os.path.exists(log_path):
        ds.write_run_log(log_path, ["python run_case.py --input <input> --output <output> --work <work>"],
                         extra={"bootstrap": {"case_id": case_id, "n_files": len(files),
                                              "n_tables": len(tables),
                                              "required_fields": required,
                                              "errors": len(errors)}})
    summary = {"case_id": case_id, "work_dir": work_dir, "output_dir": output_dir,
               "inventory_json": inv_json, "inventory_md": inv_md,
               "n_files": len(files), "n_tables": len(tables),
               "required_fields": required, "contract_source": contract_source,
               "errors": errors}
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description="Phase 0/1 bootstrap for a scientific data analysis case")
    ap.add_argument("--input", required=True, help="input directory (e.g. /input)")
    ap.add_argument("--output", default=None, help="final output directory (e.g. /app/output)")
    ap.add_argument("--work", default=None, help="work directory (e.g. /app/work)")
    ap.add_argument("--case", default=None, help="explicit path to case.json")
    ap.add_argument("--task", default=None, help="explicit path to task.md")
    args = ap.parse_args(argv)
    summary = bootstrap(args.input, args.output, args.work, args.case, args.task)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

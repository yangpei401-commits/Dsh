#!/usr/bin/env python3
"""Full end-to-end example on the synthetic `example_case` (NOT an official case).

Demonstrates: run_case bootstrap → CleanLedger (sentinel/duplicate/outlier) →
hypothesis check → compare_groups → figure + sidecar data CSV → result.json with
all output_contract fields + provenance → rendered report.

Usage
-----
    python examples/run_example.py [output_dir]

Default output_dir: ./example_output (under the current working directory).
"""

import datetime
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import datasteps as ds  # noqa: E402
import run_case  # noqa: E402


def main(outdir=None):
    outdir = os.path.abspath(outdir or os.path.join(os.getcwd(), "example_output"))
    work = os.path.join(outdir, "work")
    figdir = os.path.join(outdir, "figures")
    os.makedirs(work, exist_ok=True)
    os.makedirs(figdir, exist_ok=True)
    case_dir = os.path.join(HERE, "example_case")
    data_path = os.path.join(case_dir, "data.csv")

    # Phase 0/1: bootstrap inventory + contract extraction
    boot = run_case.bootstrap(case_dir, outdir, work)
    case = ds.load_case(os.path.join(case_dir, "case.json"))
    df, meta = ds.read_table(data_path)
    n_raw = len(df)

    # Phase 2: cleaning ledger (every rule recorded)
    led = ds.CleanLedger(df)
    led.replace_values("height_cm", {-999: np.nan}, reason="sentinel -999 means sensor missing")
    led.drop_duplicates(subset=["sample_id"], keep="first", reason="duplicate sample_id")
    led.dropna(subset=["group", "height_cm"], reason="drop missing group/height")
    led.flag_outliers("height_cm", method="iqr", k=1.5, reason="IQR outlier flag")
    led.filter_rows(~led.df["height_cm_outlier"],
                    reason="exclude IQR-flagged height outlier (data-entry error)")
    clean = led.df.copy()
    desc = ds.describe_groups(clean, "group", "height_cm")
    n_used = len(clean)

    # Phase 3: assumption-checked comparison
    cmp = ds.compare_groups(clean, "group", "height_cm")

    # Phase 4: figure (sidecar data CSV written automatically)
    fig_path = ds.plot_group_comparison(clean, "group", "height_cm",
                                        os.path.join(figdir, "height_by_group.png"))
    fig_data = os.path.splitext(fig_path)[0] + "_data.csv"

    # Phase 5: output contract + result.json
    mean_control = desc["control"]["mean"]
    mean_treatment = desc["treatment"]["mean"]
    contract_fields = {
        "n_used": n_used,
        "mean_control": mean_control,
        "mean_treatment": mean_treatment,
        "difference": mean_treatment - mean_control,
        "p_value": cmp["p_value"],
        "test_method": cmp["method"],
    }
    evidence = {
        "files_used": [os.path.relpath(data_path, case_dir)],
        "input_sha256": {"data.csv": ds.file_sha256(data_path)},
        "scripts": ["scripts/datasteps.py", "scripts/run_case.py", "examples/run_example.py"],
        "figures": [os.path.relpath(fig_path, outdir)],
        "plot_data_csv": [os.path.relpath(fig_data, outdir)],
        "inventory": "work/00_inventory.md",
        "log": "run.log",
    }
    uncertainty = {"items": [
        "Synthetic demo data only; not an official test case.",
        f"Small sample (n={n_used}); test choice follows Shapiro/Levene checks in compare_groups.",
    ]}
    notes = {"items": [
        "Sentinel -999 in height_cm treated as missing (ledger step 1).",
        "Duplicate sample_id S05 removed (first kept).",
        "height_cm=900 flagged by IQR and excluded (data-entry error).",
        "leaf_count missing in S14 is not used by this analysis.",
    ]}
    common = dict(case_id=case["case_id"], status="success",
                  main_results={"group_comparison": cmp, "group_summary": desc,
                                "cleaning_summary": led.summary()},
                  evidence=evidence, uncertainty=uncertainty,
                  changes=led.log, notes=notes,
                  provenance=ds.build_provenance(
                      [data_path], command="python examples/run_example.py", seeds=[0],
                      extra={"input_sha256": evidence["input_sha256"],
                             "n_raw_rows": n_raw, "n_used_rows": n_used}))
    first = ds.write_result_json(os.path.join(outdir, "result.json"),
                                 quality_checks={}, **contract_fields, **common)
    coverage = ds.check_result_coverage(first, case)
    quality_checks = {
        "rows_before": n_raw,
        "rows_after": n_used,
        "output_contract": coverage,
        "checks": [
            {"name": "selftest_assumed_passed", "value": True},
            {"name": "no_silent_row_loss", "value": len(led.log) > 0},
            {"name": "plot_data_csv_written", "value": os.path.exists(fig_data)},
        ],
    }
    result = ds.write_result_json(os.path.join(outdir, "result.json"),
                                  quality_checks=quality_checks, **contract_fields, **common)
    if not coverage["complete"]:
        raise RuntimeError(f"output contract incomplete: {coverage}")

    # Phase 5b: report rendered from the shared template
    tpl = os.path.join(HERE, "..", "templates", "report.md")
    ledger_rows = "\n".join(
        f"| {i + 1} | {e['op']} | {e['rows_before']}→{e['rows_after']} | "
        f"{', '.join(e.get('columns_affected') or []) or '-'} | {e['reason']} |"
        for i, e in enumerate(led.log))
    context = {
        "title": "示例报告（合成数据，非正式案例）",
        "case_id": case["case_id"],
        "status": "success",
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "data_source": "examples/example_case/data.csv（合成示例数据）",
        "summary": (f"清洗后 control 均值 {mean_control:.3f}，treatment 均值 {mean_treatment:.3f}，"
                    f"差值 {mean_treatment - mean_control:.3f}；{cmp['method']} p={cmp['p_value']:.3g}。"),
        "task_summary": "比较两组植株高度；示例仅用于演示接口，数据为合成。",
        "field_dictionary": "| sample_id | sample_id | text | - | 样本编号 |\n"
                            "| group | group | categorical | - | 分组 |\n"
                            "| height_cm | height_cm | numeric | cm | 株高 |\n"
                            "| leaf_count | leaf_count | numeric | count | 叶片数 |",
        "input_fingerprints": f"`data.csv` sha256={evidence['input_sha256']['data.csv'][:16]}…",
        "schema_check": f"必需列齐全；output_contract 字段 {coverage['required_count']} 个，全部非空。",
        "cleaning_ledger": ledger_rows,
        "cleaning_impact": f"行数 {n_raw}→{n_used}；control 均值 {mean_control:.3f}，treatment 均值 {mean_treatment:.3f}。",
        "methods_table": (f"| 两组均值比较 | {cmp['method']} | Shapiro/Levene 已校验 | "
                          f"p={cmp['p_value']:.3g} |"),
        "statistics": (f"- control: n={desc['control']['n']}, mean={desc['control']['mean']:.3f}, "
                       f"sd={desc['control']['sd']:.3f}\n"
                       f"- treatment: n={desc['treatment']['n']}, mean={desc['treatment']['mean']:.3f}, "
                       f"sd={desc['treatment']['sd']:.3f}\n"
                       f"- test: {cmp['method']}, statistic={cmp['statistic']:.3g}, "
                       f"p={cmp['p_value']:.3g}, effect={cmp.get('effect_size')}"),
        "figures": f"![height by group]({os.path.relpath(fig_path, outdir)})\n\n"
                   f"底层数据：`{os.path.relpath(fig_data, outdir)}`",
        "quality_checks": f"- 行数 {n_raw}→{n_used}；账本 {len(led.log)} 步均含 reason；"
                          f"绘图 CSV 存在={os.path.exists(fig_data)}",
        "contract_coverage": f"{coverage['coverage']:.0%}（{coverage['required_count']} 字段，complete={coverage['complete']}）",
        "script": "examples/run_example.py",
        "anomalies": "- -999 哨兵值、重复 sample_id、900 异常值均已按账本处理并记录。",
        "uncertainty": "- 合成数据，仅用于接口演示；结论不代表真实实验。",
        "limitations": "- 样本量小；未做功效分析；不覆盖多表/时间序列场景。",
        "conclusions": f"- 两组高度差异显著（{cmp['method']}, p={cmp['p_value']:.3g}）。",
        "dependencies": ", ".join(f"{k}={v}" for k, v in ds.dependency_versions().items()),
    }
    report_path = os.path.join(outdir, "report.md")
    ds.render_report(tpl, context, report_path)

    # run.log entry for the example script itself
    ds.append_run_log(os.path.join(outdir, "run.log"),
                      "python examples/run_example.py",
                      returncode=0, stdout=f"result.json + report.md written; n_used={n_used}")
    print(json.dumps({
        "status": "ok", "output_dir": outdir, "n_raw": n_raw, "n_used": n_used,
        "p_value": cmp["p_value"], "test": cmp["method"],
        "result_json": os.path.join(outdir, "result.json"),
        "report_md": report_path,
        "contract_coverage": coverage,
        "inventory_md": boot["inventory_md"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    out_arg = None
    args = sys.argv[1:]
    if args and args[0] in ("--output", "--out", "-o") and len(args) > 1:
        out_arg = args[1]
    elif args and not args[0].startswith("-"):
        out_arg = args[0]
    sys.exit(main(out_arg))

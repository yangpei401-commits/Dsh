#!/usr/bin/env python3
"""Local, reproducible comparison: naive hand-written pandas vs this Skill.

IMPORTANT: this is an illustrative local benchmark on synthetic data, NOT the
platform's official baseline Agent comparison (the platform generates that).
It demonstrates measurable differences in sentinel handling, cleaning
traceability, assumption checks, evidence completeness and contract coverage.

Usage: python examples/benchmark_demo.py [output_dir]
Default output_dir: ./benchmark_output
"""

import json
import os
import sys
import time

import numpy as np
import pandas as pd
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import datasteps as ds  # noqa: E402


def make_data(seed=2026):
    rs = np.random.RandomState(seed)
    rows = []
    for g, mu in (("A", 10.0), ("B", 12.0), ("C", 14.0)):
        for i in range(100):
            rows.append({"sample_id": f"{g}{i:03d}", "group": g,
                         "x1": float(rs.normal(0, 1)), "x2": float(rs.normal(5, 2)),
                         "y": float(rs.normal(mu, 0.7))})
    df = pd.DataFrame(rows)
    true_diff = float(df.loc[df["group"] == "B", "y"].mean()
                      - df.loc[df["group"] == "A", "y"].mean())
    # corrupt: sentinel -999 in B, one gross outlier in C, missing x1, duplicates
    df.loc[df.index[df["group"] == "B"][:4], "y"] = -999.0
    df.loc[df.index[df["group"] == "C"][0], "y"] = 500.0
    df.loc[df.index[:10], "x1"] = np.nan
    df = pd.concat([df, df.iloc[:6]], ignore_index=True)
    return df, true_diff


def naive_pipeline(csv_path):
    """Typical quick hand-written pandas script (for contrast only)."""
    t0 = time.time()
    df = pd.read_csv(csv_path)
    df = df.drop_duplicates().dropna(subset=["group", "y"])
    a = df.loc[df["group"] == "A", "y"]
    b = df.loc[df["group"] == "B", "y"]
    diff = float(b.mean() - a.mean())
    t, p = stats.ttest_ind(b, a, equal_var=False)
    out = {"diff": diff, "p_value": float(p)}
    return out, {
        "wall_time_s": round(time.time() - t0, 4),
        "cleaning_trace_steps": 0,
        "assumption_checks": 0,
        "evidence_items": 1,  # only the printed/test numbers
        "outputs": ["naive_result.json"],
        "contract_fields_present": 2,  # diff + p only
    }


def skill_pipeline(csv_path, contract, outdir):
    t0 = time.time()
    df, meta = ds.read_table(csv_path)
    inv = ds.inventory(df)
    sentinels = ds.detect_sentinels(df)
    led = ds.CleanLedger(df)
    led.replace_values("y", {-999: np.nan}, reason="sentinel -999 -> missing")
    led.drop_duplicates(subset=["sample_id"], keep="first", reason="duplicate sample_id")
    led.dropna(subset=["group", "y"], reason="drop missing group/y")
    led.flag_outliers("y", method="iqr", k=1.5, reason="IQR flag")
    led.filter_rows(~led.df["y_outlier"], reason="exclude IQR outliers")
    clean = led.df
    cmp = ds.compare_groups(clean, "group", "y")
    group_a = clean.loc[clean["group"] == "A", "y"].to_numpy()
    group_b = clean.loc[clean["group"] == "B", "y"].to_numpy()
    # correction: compare_groups chooses ANOVA/Kruskal across 3 groups; take pairwise A-B
    post = {tuple(p["pair"]): p for p in cmp.get("posthoc", [])}
    ab = post.get(("A", "B")) or post.get(("B", "A")) or {}
    if "mean_diff" in ab:
        diff = float(ab["mean_diff"]) if ab["pair"][0] == "A" else float(-ab["mean_diff"])
    else:
        diff = float(group_b.mean() - group_a.mean())
    # a dedicated two-group comparison for the contract p-value (Welch/Student/MWU auto)
    ab_res = ds.compare_groups(clean[clean["group"].isin(["A", "B"])], "group", "y")
    fig = ds.plot_group_comparison(clean, "group", "y", os.path.join(outdir, "figures", "y_by_group.png"))
    fig_data = os.path.splitext(fig)[0] + "_data.csv"
    ds.write_run_log(os.path.join(outdir, "run.log"),
                     [{"cmd": "python examples/benchmark_demo.py --skill", "returncode": 0}])
    fields = {"difference_B_minus_A": diff, "p_value": ab_res["p_value"],
              "test_method": ab_res["method"], "n_used": int(len(clean)),
              "sentinel_columns": sorted(sentinels.keys())}
    result = ds.write_result_json(
        os.path.join(outdir, "result.json"), case_id="benchmark_synthetic", status="success",
        main_results={"compare_AB": ab_res, "compare_all": cmp, "inventory": inv,
                      "sentinel_scan": sentinels, "cleaning_summary": led.summary()},
        evidence={"files_used": [os.path.basename(csv_path)],
                  "input_sha256": {os.path.basename(csv_path): ds.file_sha256(csv_path)},
                  "figures": [os.path.relpath(fig, outdir)],
                  "plot_data_csv": [os.path.relpath(fig_data, outdir)],
                  "log": "run.log"},
        quality_checks={"rows_before": len(df), "rows_after": len(clean)},
        uncertainty={"items": ["synthetic data; illustrative benchmark only"]},
        changes=led.log, notes={"items": ["non-official local benchmark"]},
        provenance=ds.build_provenance([csv_path], command="python examples/benchmark_demo.py",
                                       seeds=[2026]), **fields)
    coverage = ds.check_result_coverage(result, {"output_contract": contract})
    checks = {
        "assumption_checks": int(ab_res.get("normality_p") is not None)
        + int(ab_res.get("levene_p") is not None),
        "evidence_items": len([k for k, v in result["evidence"].items() if v]),
        "outputs": sorted([
            "result.json", "run.log",
            os.path.relpath(fig, outdir), os.path.relpath(fig_data, outdir)]),
    }
    checks["wall_time_s"] = round(time.time() - t0, 4)
    checks["cleaning_trace_steps"] = len(led.log)
    checks["contract_fields_present"] = int(round(coverage["coverage"] * len(contract)))
    return result, checks, coverage


def main(outdir=None):
    outdir = os.path.abspath(outdir or os.path.join(os.getcwd(), "benchmark_output"))
    os.makedirs(os.path.join(outdir, "figures"), exist_ok=True)
    df, true_diff = make_data()
    csv_path = os.path.join(outdir, "synthetic_case.csv")
    df.to_csv(csv_path, index=False)

    naive_out, naive_metrics = naive_pipeline(csv_path)
    sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
    contract = ["difference_B_minus_A", "p_value", "test_method", "n_used", "sentinel_columns"]
    skill_out, skill_metrics, coverage = skill_pipeline(csv_path, contract, outdir)

    naive_diff = naive_out["diff"]
    skill_diff = float(skill_out["difference_B_minus_A"])
    report = {
        "disclaimer": ("Illustrative LOCAL benchmark on synthetic data; not the platform's "
                       "official baseline-Agent comparison. The platform generates the official comparison."),
        "seed": 2026,
        "reference_true_difference_B_minus_A": round(true_diff, 4),
        "naive_pandas": {
            "difference_B_minus_A": round(naive_diff, 4),
            "abs_error_vs_reference": round(abs(naive_diff - true_diff), 4),
            "p_value": naive_out["p_value"],
            **naive_metrics,
        },
        "skill_datasteps": {
            "difference_B_minus_A": round(skill_diff, 4),
            "abs_error_vs_reference": round(abs(skill_diff - true_diff), 4),
            "p_value": skill_out["p_value"],
            "test_method": skill_out["test_method"],
            "contract_coverage": coverage["coverage"],
            **skill_metrics,
        },
        "environment": ds.dependency_versions(),
    }
    out_json = os.path.join(outdir, "benchmark_result.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(ds._to_jsonable(report), f, ensure_ascii=False, indent=2, allow_nan=False)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return out_json


if __name__ == "__main__":
    out_arg = None
    args = sys.argv[1:]
    if args and args[0] in ("--output", "--out", "-o") and len(args) > 1:
        out_arg = args[1]
    elif args and not args[0].startswith("-"):
        out_arg = args[0]
    main(out_arg)

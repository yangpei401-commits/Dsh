#!/usr/bin/env python3
"""auto_analyze.py — one-command exploratory analysis pipeline for one case.

Runs Phase 0–5 automatically and writes honest partial deliverables early, so
the agent can refine task-specific answers instead of starting from an empty
directory:

  /app/output/result.json    exploratory main_results + evidence + quality_checks
                             + changes + notes + provenance; output_contract fields
                             are filled ONLY when a unique value already exists
  /app/output/report.md      auto-generated exploratory report (numbers from results)
  /app/output/figures/       distributions, group comparisons, correlation heatmap,
                             residual diagnostics, confusion matrix, elbow curve
                             (each figure has a sidecar *_data.csv)
  /app/output/run.log        dependency versions + auto-run record
  /app/work/                 inventory (from run_case), clustering labels CSV,
                             full analysis JSON (auto_analysis.json)

Important: this is a generic exploratory pass, not a solved task. It never
deletes rows, never invents output_contract values, sets status="partial", and
lists the assumptions/limits in notes & uncertainty. The agent must verify the
matching output_contract fields and update result.json/report.md for the task.

Usage
-----
    python /skills/weekly-skill/scripts/auto_analyze.py \
        --input /input --output /app/output --work /app/work
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import datasteps as ds  # noqa: E402
import run_case  # noqa: E402


def _slug(s):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(s))[:80]


def _iter_tables(input_dir):
    """Yield (source_name, DataFrame, info, read_error) for tabular input files."""
    for info in ds.discover_inputs(input_dir):
        base = os.path.basename(info["path"]).lower()
        if base in ("case.json", "task.md"):
            continue
        if info["ext"] not in run_case.DATA_EXTS:
            continue
        try:
            data, meta = ds.read_table(info["abs_path"])
        except Exception as e:
            yield info["path"], None, {"format": info["ext"], "error": f"{type(e).__name__}: {e}"}, True
            continue
        if isinstance(data, dict):
            for name, df in data.items():
                if df is None or len(df) == 0 or getattr(df, "shape", (0, 0))[1] == 0:
                    continue  # skip empty sheets/tables (recorded in run_case inventory)
                yield f"{info['path']}::{name}", df, {
                    "format": meta.get("format"), "table": name,
                    "sha256": info.get("sha256"), "warnings": meta.get("warnings", [])}, False
        else:
            if data is None or len(data) == 0 or data.shape[1] == 0:
                continue
            yield info["path"], data, {
                "format": meta.get("format"), "table": meta.get("table"),
                "sheet": meta.get("sheet"), "sha256": info.get("sha256"),
                "warnings": meta.get("warnings", [])}, False


def _numeric_cols(df):
    out = []
    for c in df.columns:
        s = df[c]
        if ds._pd.api.types.is_numeric_dtype(s) and not ds._pd.api.types.is_bool_dtype(s):
            if s.notna().any() and s.nunique(dropna=True) > 1:
                out.append(c)
    return out


def _categorical_cols(df, numeric):
    out = []
    for c in df.columns:
        s = df[c]
        if ds._pd.api.types.is_datetime64_any_dtype(s):
            continue
        k = int(s.nunique(dropna=True))
        if c in numeric:
            # numeric group codes (e.g. Wine class = 1/2/3): integer-like, few levels
            if 2 <= k <= 10:
                vals = ds._pd.to_numeric(s, errors="coerce").dropna()
                try:
                    if bool(((vals - vals.round()).abs() < 1e-9).all()):
                        out.append(c)
                except Exception:
                    pass
            continue
        if 2 <= k <= 12:
            out.append(c)
    return out


def analyze_table(source, df, info, fig_dir, work_dir):
    """Explore one table: inventory, descriptive, group tests, correlation, OLS,
    classification, clustering, figures. Never mutates df or deletes rows."""
    table_id = _slug(source)
    res = {"source": source, "info": info, "n_rows": int(len(df)), "n_cols": int(df.shape[1]),
           "inventory": ds.inventory(df), "sentinels": ds.detect_sentinels(df),
           "figures": [], "plot_data_csv": [], "errors": [], "warnings": []}
    numeric = _numeric_cols(df)
    cats = _categorical_cols(df, numeric)
    res["numeric_columns"] = [str(c) for c in numeric]
    res["categorical_columns"] = [str(c) for c in cats]
    if not numeric:
        res["warnings"].append("no numeric columns with variation; only inventory produced")
        return res

    # descriptive
    try:
        res["descriptive"] = ds.describe_numeric(df, numeric[:30])
    except Exception as e:
        res["errors"].append({"step": "describe_numeric", "error": str(e)})

    # group comparisons (categorical x numeric), never comparing a column to itself
    gc = {}
    for cat in cats[:2]:
        for val in numeric[:15]:
            if str(val) == str(cat):
                continue
            key = f"{cat}__{val}"
            try:
                gc[key] = ds.compare_groups(df, cat, val)
            except Exception as e:
                gc[key] = {"error": f"{type(e).__name__}: {e}",
                           "group": str(cat), "value": str(val)}
    res["group_comparisons"] = gc
    if len(gc) > 1:
        res["warnings"].append(
            f"{len(gc)} group comparisons generated without a task-specific hypothesis; "
            "p-values are exploratory and not corrected across all pairs — verify target comparison")

    # figures: group boxplots for first categorical column x up to 3 other numeric columns
    if cats:
        for val in [v for v in numeric if str(v) != str(cats[0])][:3]:
            try:
                out = os.path.join(fig_dir, f"{table_id}__{_slug(cats[0])}__{_slug(val)}_box.png")
                p = ds.plot_group_comparison(df, cats[0], val, out)
                res["figures"].append(os.path.relpath(p, os.path.dirname(fig_dir)))
                res["plot_data_csv"].append(os.path.relpath(os.path.splitext(p)[0] + "_data.csv",
                                                            os.path.dirname(fig_dir)))
            except Exception as e:
                res["errors"].append({"step": f"plot_group_comparison:{cats[0]}:{val}", "error": str(e)})

    # distributions (up to 6 numeric columns)
    for val in numeric[:6]:
        try:
            out = os.path.join(fig_dir, f"{table_id}__{_slug(val)}_dist.png")
            p = ds.plot_distribution(df, val, out)
            res["figures"].append(os.path.relpath(p, os.path.dirname(fig_dir)))
            res["plot_data_csv"].append(os.path.relpath(os.path.splitext(p)[0] + "_data.csv",
                                                        os.path.dirname(fig_dir)))
        except Exception as e:
            res["errors"].append({"step": f"plot_distribution:{val}", "error": str(e)})

    # correlation
    if len(numeric) >= 2:
        try:
            corr = ds.correlation(df, numeric[:15], method="pearson", nan_policy="pairwise")
            res["correlation"] = {
                "method": "pearson", "nan_policy": "pairwise", "n": corr["n"],
                "columns": [str(c) for c in corr["r"].columns],
                "r": corr["r"], "p_value": corr["p_value"],
                "ci95_low": corr["ci95_low"], "ci95_high": corr["ci95_high"],
                "n_pairs": corr["n_pairs"],
            }
            out = os.path.join(fig_dir, f"{table_id}__correlation_heatmap.png")
            p = ds.plot_correlation_heatmap(df, numeric[:15], out=out, method="pearson")
            res["figures"].append(os.path.relpath(p, os.path.dirname(fig_dir)))
            for suf in ("_corr_r.csv", "_corr_p.csv", "_corr_n.csv"):
                res["plot_data_csv"].append(os.path.relpath(os.path.splitext(p)[0] + suf,
                                                            os.path.dirname(fig_dir)))
        except Exception as e:
            res["errors"].append({"step": "correlation", "error": str(e)})

    # OLS: last numeric column as exploratory target (clearly labelled)
    if len(numeric) >= 2:
        target = numeric[-1]
        features = numeric[:-1][:15]
        try:
            o = ds.ols(df, target, features)
            res["ols"] = {"note": "exploratory: target = last numeric column; verify target against task.md",
                          "target": str(target), "features": [str(f) for f in features],
                          "result": o}
            out = os.path.join(fig_dir, f"{table_id}__residual_diagnostics.png")
            p = ds.plot_residual_diagnostics(df, target, features, out)
            res["figures"].append(os.path.relpath(p, os.path.dirname(fig_dir)))
            res["plot_data_csv"].append(os.path.relpath(os.path.splitext(p)[0] + "_data.csv",
                                                        os.path.dirname(fig_dir)))
        except Exception as e:
            res["errors"].append({"step": "ols", "error": str(e)})

    # classification: categorical target (2-10 classes) x numeric features
    clf = {}
    for cat in cats[:2]:
        y = df[cat]
        vc = y.value_counts(dropna=True)
        if not (2 <= len(vc) <= 10) or int(vc.min()) < 2:
            continue
        feats = [f for f in numeric[:16] if str(f) != str(cat)][:15]
        if not feats:
            continue
        try:
            logit = ds.train_test_evaluate_classifier(df, cat, feats, method="logistic",
                                                      test_size=0.2, random_state=42)
            knn_tt = ds.train_test_evaluate_classifier(df, cat, feats, method="knn",
                                                       k=5, test_size=0.2, random_state=42)
            knn_cv = ds.cross_validate_classifier(df, cat, feats, method="knn",
                                                  k=5, folds=5, random_state=42)
            clf[str(cat)] = {"logistic_test": logit, "knn_test": knn_tt, "knn_cv": knn_cv}
            out = os.path.join(fig_dir, f"{table_id}__confusion__{_slug(cat)}.png")
            p = ds.plot_confusion_matrix(logit, out)
            res["figures"].append(os.path.relpath(p, os.path.dirname(fig_dir)))
            res["plot_data_csv"].append(os.path.relpath(os.path.splitext(p)[0] + "_confusion.csv",
                                                        os.path.dirname(fig_dir)))
        except Exception as e:
            res["errors"].append({"step": f"classification:{cat}", "error": str(e)})
    if clf:
        res["classification"] = clf

    # clustering: k=2..6, choose by max silhouette (exclude label-like numeric codes if possible)
    if len(numeric) >= 2:
        non_label = [c for c in numeric if str(c) not in [str(x) for x in cats]]
        feats = (non_label if len(non_label) >= 2 else numeric)[:8]
        try:
            n_complete = int(df[feats].dropna().shape[0])
            k_max = max(2, min(6, n_complete // 10 if n_complete >= 40 else 4))
            if n_complete >= 4 and k_max >= 2:
                curve = ds.elbow_curve(df, feats, k_range=range(2, k_max + 1),
                                       random_state=42, n_init=3)
                valid = [c for c in curve if c.get("silhouette") is not None]
                best = max(valid, key=lambda c: c["silhouette"]) if valid else curve[0]
                km = ds.kmeans(df, feats, n_clusters=best["k"], random_state=42, n_init=10)
                labels_path = os.path.join(work_dir, f"{table_id}__cluster_labels_k{best['k']}.csv")
                labels_df = df[[c for c in [df.columns[0]] if c in df.columns]].copy()
                labels_df["cluster"] = km["labels"]
                labels_df.to_csv(labels_path, index=False)
                res["clustering"] = {
                    "note": "exploratory KMeans; k chosen by maximum silhouette in k_range",
                    "features": [str(f) for f in feats], "k_range": list(range(2, k_max + 1)),
                    "elbow_curve": curve, "best_k": int(best["k"]),
                    "best_silhouette": best.get("silhouette"),
                    "inertia": km["inertia"], "silhouette": km["silhouette"],
                    "cluster_sizes": km["cluster_sizes"],
                    "centroids_original": km["centroids_original"],
                    "labels_csv": os.path.relpath(labels_path, work_dir),
                    "labels_note": km["labels_note"]}
                out = os.path.join(fig_dir, f"{table_id}__kmeans_elbow.png")
                p = ds.plot_elbow_curve(curve, out)
                res["figures"].append(os.path.relpath(p, os.path.dirname(fig_dir)))
                res["plot_data_csv"].append(os.path.relpath(os.path.splitext(p)[0] + "_data.csv",
                                                            os.path.dirname(fig_dir)))
        except Exception as e:
            res["errors"].append({"step": "clustering", "error": str(e)})
    return res


def _build_report(case_id, tables, contract_info, path_files, generated_at):
    lines = [f"# Auto exploratory report — `{case_id}`", "",
             f"- generated_at: {generated_at}",
             "- 本文由 `scripts/auto_analyze.py` 自动生成，属于**探索性部分结果**（status=partial）：",
             "  所有数字来自同一份 result.json / 图底层 CSV；任务特定结论需 Agent 核对后更新。", "",
             "## 1. 输入与盘点", ""]
    for t in tables:
        src = t["source"]
        if t.get("error"):
            lines.append(f"- `{src}`: 读取失败 — {t['error']}")
            continue
        lines.append(f"### `{src}` — {t['n_rows']} 行 × {t['n_cols']} 列")
        inv = t.get("inventory", {})
        lines.append(f"- 重复行: {inv.get('n_duplicate_rows')}；缺失单元格总数: {inv.get('n_missing_total')}；"
                     f"数值列: {len(t.get('numeric_columns', []))}；类别候选列: {t.get('categorical_columns', [])}")
        if t.get("sentinels"):
            lines.append(f"- 哨兵值候选（需人工确认是否代表缺失）: `{t['sentinels']}`")
        if t.get("errors"):
            lines.append(f"- 自动步骤错误: `{t['errors']}`")
    lines += ["", "## 2. 描述统计（摘要）", ""]
    for t in tables:
        if t.get("error") or "descriptive" not in t:
            continue
        lines.append(f"### `{t['source']}`")
        lines += ["| 变量 | n | 缺失 | mean | sd | median | IQR | 95% CI |", "|---|---|---|---|---|---|---|---|"]
        for c, d in t["descriptive"]["columns"].items():
            ci = (f"[{d['ci95_low']:.3g}, {d['ci95_high']:.3g}]"
                  if d.get("ci95_low") is not None else "NA")
            mean = f"{d['mean']:.4g}" if d.get("mean") is not None else "NA"
            sd = f"{d['sd']:.4g}" if d.get("sd") is not None else "NA"
            med = f"{d['median']:.4g}" if d.get("median") is not None else "NA"
            iqr = (f"{d['q3'] - d['q1']:.4g}" if d.get("q1") is not None else "NA")
            lines.append(f"| {c} | {d['n']} | {d['n_missing']} | {mean} | {sd} | {med} | {iqr} | {ci} |")
    lines += ["", "## 3. 分组比较（自动检验，多重比较未跨组校正）", ""]
    for t in tables:
        if t.get("error"):
            continue
        for key, r in (t.get("group_comparisons") or {}).items():
            if "error" in r:
                lines.append(f"- `{t['source']}` / {key}: 未完成 — {r['error']}")
                continue
            lines.append(f"- `{t['source']}` / {key}: {r.get('method')}，p={r.get('p_value'):.4g}，"
                         f"效应量={r.get('effect_size')} ({r.get('effect_size_name')})，"
                         f"前提 normal={r.get('assumptions', {}).get('normal')}, "
                         f"equal_variance={r.get('assumptions', {}).get('equal_variance')}")
    lines += ["", "## 4. 相关结构（Pearson，pairwise）", ""]
    for t in tables:
        c = t.get("correlation")
        if not c:
            continue
        lines.append(f"### `{t['source']}` — n={c['n']}")
        cols = c["columns"]
        # show strongest absolute correlations
        r = c["r"]
        pairs = []
        for i in range(len(cols)):
            for j in range(i + 1, len(cols)):
                try:
                    val = float(r.loc[cols[i], cols[j]])
                    p = float(c["p_value"].loc[cols[i], cols[j]])
                    lo = float(c["ci95_low"].loc[cols[i], cols[j]])
                    hi = float(c["ci95_high"].loc[cols[i], cols[j]])
                    if val == val:
                        pairs.append((abs(val), cols[i], cols[j], val, p, lo, hi))
                except Exception:
                    continue
        pairs.sort(reverse=True)
        lines += ["| 变量对 | r | p | 95% CI |", "|---|---|---|---|"]
        for _, a, b, val, p, lo, hi in pairs[:8]:
            lines.append(f"| {a} × {b} | {val:.3f} | {p:.3g} | [{lo:.3f}, {hi:.3f}] |")
    lines += ["", "## 5. 回归（探索性目标：最后一个数值列）", ""]
    for t in tables:
        o = t.get("ols")
        if not o:
            continue
        r = o["result"]; dg = r["diagnostics"]
        lines.append(f"- `{t['source']}`：target=`{o['target']}`，features={o['features']}，"
                     f"n={r['n']}，R²={r['r_squared']:.4f}，adjusted R²={r['adjusted_r_squared']:.4f}")
        lines.append(f"  - 诊断：Shapiro p={dg.get('residual_shapiro_p')}, "
                     f"DW={dg.get('durbin_watson')}, Breusch-Pagan p={dg.get('breusch_pagan_p')}, "
                     f"max VIF={dg.get('max_vif')}, cond={dg.get('condition_number')}")
    lines += ["", "## 6. 分类（分层留出 + 5 折 CV）", ""]
    for t in tables:
        clf = t.get("classification")
        if not clf:
            continue
        for cat, m in clf.items():
            lt = m["logistic_test"]; cv = m["knn_cv"]
            lines.append(f"- `{t['source']}` / target=`{cat}`：逻辑回归留出 accuracy={lt['accuracy']:.4f}、"
                         f"macro F1={lt['macro_f1']:.4f}（n_test={lt['n_test']}）；"
                         f"k-NN 5 折 CV accuracy={cv['accuracy_mean']:.4f}±{cv['accuracy_sd']:.4f}、"
                         f"macro F1={cv['macro_f1_mean']:.4f}")
            lines.append(f"  - 逻辑回归混淆矩阵（行=真实，列=预测，labels={lt['labels']}）: `{lt['confusion_matrix']}`")
    lines += ["", "## 7. 聚类（探索性 KMeans，肘部法 + 轮廓系数）", ""]
    for t in tables:
        c = t.get("clustering")
        if not c:
            continue
        lines.append(f"- `{t['source']}`：features={c['features']}，best k={c['best_k']}，"
                     f"silhouette={c['best_silhouette']:.4f}，inertia={c['inertia']:.4g}，"
                     f"cluster_sizes={c['cluster_sizes']}")
    lines += ["", "## 8. 图表与底层数据", ""]
    for t in tables:
        if t.get("error"):
            continue
        for f in t.get("figures", []):
            lines.append(f"- `{f}`（底层数据：`{os.path.splitext(f)[0]}_data.csv` 等）")
    lines += ["", "## 9. 输出契约与下一步", ""]
    if contract_info.get("required"):
        lines.append(f"- 必需字段（{len(contract_info['required'])}）：" +
                     ", ".join(f"`{x}`" for x in contract_info["required"]))
        lines.append(f"- 自动唯一匹配: {list(contract_info.get('matched', {}).keys())}")
        lines.append(f"- 仍需人工核对/填写: {contract_info.get('missing', [])}")
        if contract_info.get("ambiguous"):
            lines.append(f"- 存在多个候选值（未自动选择）: {list(contract_info['ambiguous'].keys())}")
    else:
        lines.append("- 未从 case.json/task.md 解析到 output_contract；请人工提取必需字段并回填。")
    lines += ["- 自动结果只用于节省起步时间；请按 `templates/checklist.md` 核对清洗规则、目标变量、"
              "检验选择与报告数字，再把 `status` 更新为 `success`（或保留 `partial` 并写明边界）。", ""]
    return "\n".join(lines)


def run(input_dir, output_dir=None, work_dir=None, case_path=None, task_path=None):
    t0 = time.time()
    input_dir = os.path.abspath(input_dir)
    work_dir = os.path.abspath(work_dir or os.path.join(os.getcwd(), "work"))
    output_dir = os.path.abspath(output_dir or os.path.join(os.getcwd(), "output"))
    fig_dir = os.path.join(output_dir, "figures")
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(fig_dir, exist_ok=True)

    boot = run_case.bootstrap(input_dir, output_dir, work_dir, case_path, task_path)
    case_path = case_path or run_case._find_first(input_dir, ["case.json"])
    case = None
    if case_path and os.path.exists(case_path):
        try:
            case = ds.load_case(case_path)
        except Exception as e:
            print(f"[auto_analyze] warn: load_case failed: {e}", file=sys.stderr)
    if case is None:
        case = {"case_id": boot["case_id"], "required_fields": boot.get("required_fields", []),
                "output_contract": {}, "raw": {}, "path": case_path}

    tables, read_errors = [], []
    for source, df, info, err in _iter_tables(input_dir):
        if err:
            read_errors.append(info)
            tables.append({"source": source, "error": info.get("error", "read failed")})
            continue
        try:
            tables.append(analyze_table(source, df, info, fig_dir, work_dir))
        except Exception as e:
            tables.append({"source": source, "error": f"{type(e).__name__}: {e}",
                           "n_rows": int(len(df)), "n_cols": int(df.shape[1])})

    # ---- auto_summary: only unambiguous, clearly named primary values ----
    auto = {}
    group_flat, clf_count, ols_count, cluster_count = [], 0, 0, 0
    for t in tables:
        if t.get("error"):
            continue
        for key, r in (t.get("group_comparisons") or {}).items():
            if "error" not in r:
                group_flat.append((t["source"], key, r))
        if t.get("classification"):
            clf_count += sum(1 for v in t["classification"].values() if "logistic_test" in v)
        if t.get("ols"):
            ols_count += 1
        if t.get("clustering"):
            cluster_count += 1
    if len(tables) == 1 and not tables[0].get("error"):
        t0_ = tables[0]
        inv = t0_["inventory"]
        auto.update({"n_rows": t0_["n_rows"], "n_columns": t0_["n_cols"],
                     "n_duplicate_rows": inv.get("n_duplicate_rows"),
                     "n_missing_total": inv.get("n_missing_total"),
                     "numeric_column_count": len(t0_.get("numeric_columns", [])),
                     "sentinel_columns": sorted((t0_.get("sentinels") or {}).keys())})
    if ols_count == 1:
        for t in tables:
            if t.get("ols"):
                o = t["ols"]["result"]
                auto.update({"r_squared": o["r_squared"],
                             "adjusted_r_squared": o["adjusted_r_squared"],
                             "rmse": o.get("rmse"), "mae": o.get("mae"),
                             "ols_n": o["n"], "ols_target": t["ols"]["target"],
                             "ols_residual_se": o.get("residual_se")})
                break
    if clf_count == 1:
        for t in tables:
            if t.get("classification"):
                cat, m = next(iter(t["classification"].items()))
                lt, cv = m["logistic_test"], m["knn_cv"]
                auto.update({"accuracy": lt["accuracy"], "macro_f1": lt["macro_f1"],
                             "weighted_f1": lt["weighted_f1"], "classification_target": cat,
                             "knn_cv_accuracy": cv["accuracy_mean"],
                             "knn_cv_macro_f1": cv["macro_f1_mean"],
                             "n_test": lt["n_test"], "n_train": lt["n_train"]})
                break
    if len(group_flat) == 1:
        _, key, r = group_flat[0]
        auto.update({"p_value": r.get("p_value"), "test_method": r.get("method"),
                     "statistic": r.get("statistic"), "effect_size": r.get("effect_size"),
                     "effect_size_name": r.get("effect_size_name"),
                     "group_variable": r.get("group"), "value_variable": r.get("value"),
                     "group_comparison": key})
    if cluster_count == 1:
        for t in tables:
            if t.get("clustering"):
                c = t["clustering"]
                auto.update({"n_clusters": c["best_k"], "silhouette": c["best_silhouette"],
                             "inertia": c["inertia"]})
                break

    # ---- build result.json ----
    all_figures, all_plot_csv, input_sha = [], [], {}
    for t in tables:
        if t.get("error"):
            continue
        all_figures.extend(t.get("figures", []))
        all_plot_csv.extend(t.get("plot_data_csv", []))
        sha = (t.get("info") or {}).get("sha256")
        if sha and t["source"].split("::")[0] not in input_sha:
            input_sha[t["source"].split("::")[0]] = sha
    main_results = {
        "tables": {t["source"]: {k: v for k, v in t.items() if k not in ("source",)} for t in tables},
        "auto_summary": auto,
        "auto_mode": "exploratory; target variables/cleaning rules require task-specific verification",
    }
    notes_items = [
        "auto_analyze.py 为通用探索性流程：未删除任何行、未把哨兵值自动当缺失；请人工确认清洗规则并写入账本。",
        "分组比较对每个（类别列 × 数值列）都运行，p 值未跨全部比较校正；目标比较需按 task.md 确认并记录多重校正。",
        "OLS 目标默认取最后一个数值列；分类目标取 2–10 类的类别列；聚类 k 按轮廓系数选择——均需按任务核对。",
    ]
    if read_errors:
        notes_items.append(f"部分输入文件读取失败，见 quality_checks.read_errors：{read_errors}")
    uncertainty = {"items": [
        "自动结果是探索性部分结果（status=partial），任务特定假设与输出契约需 Agent 复核。",
        "缺失值采用按分析可用样本（pairwise/complete-case）处理，未做填补；样本量随分析变化，见各项 n。",
        "未校正的探索性多重比较可能产生假阳性；正式结论请按 SKILL.md 的 correction 参数重跑目标比较。",
    ]}
    quality_checks = {
        "auto_pass": True,
        "rows_by_table": {t["source"]: t.get("n_rows") for t in tables},
        "read_errors": read_errors,
        "contract": {"required": ds.output_contract_fields(case)},
        "table_step_errors": {t["source"]: t.get("errors") for t in tables if t.get("errors")},
    }
    temp_result = {"case_id": case.get("case_id"), "status": "partial",
                   "main_results": main_results}
    resolved = ds.resolve_contract_fields(case, temp_result)
    fixed_keys = {"case_id", "status", "main_results", "evidence", "quality_checks",
                  "uncertainty", "changes", "notes", "provenance"}
    values = {k: v for k, v in resolved["values"].items() if k not in fixed_keys}
    quality_checks["contract"].update({
        "auto_matched": {k: {"path": v.get("path") or v.get("paths"), "value": _safe(v.get("value"))}
                         for k, v in resolved["matched"].items()},
        "ambiguous": resolved["ambiguous"],
        "missing_after_auto": resolved["missing"],
    })
    notes = {"items": notes_items}
    if resolved["missing"]:
        notes["items"].append(f"以下 output_contract 字段未能唯一自动匹配，需人工填写：{resolved['missing']}")
    if resolved["ambiguous"]:
        notes["items"].append(f"以下字段存在多个候选值（未自动选择）：{list(resolved['ambiguous'].keys())}")
    evidence = {
        "files_used": sorted({t["source"].split("::")[0] for t in tables}),
        "input_sha256": input_sha,
        "scripts": ["scripts/auto_analyze.py", "scripts/run_case.py", "scripts/datasteps.py"],
        "figures": all_figures,
        "plot_data_csv": all_plot_csv,
        "inventory": os.path.join(os.path.relpath(work_dir, output_dir), "00_inventory.md"),
        "log": "run.log",
    }
    common = dict(case_id=case.get("case_id"), status="partial", main_results=main_results,
                  evidence=evidence, uncertainty=uncertainty, changes=[],
                  notes=notes, provenance={"input_sha256": input_sha,
                                          "datasteps_version": "1.3",
                                          "auto_analyze_generated_at": datetime.datetime.now().isoformat(timespec="seconds")})
    # first write without contract values to compute coverage with final structure
    full_fields = {k: v for k, v in values.items()}
    first = ds.write_result_json(os.path.join(output_dir, "result.json"),
                                 quality_checks=quality_checks, **full_fields, **common)
    cov = ds.check_result_coverage(first, case)
    quality_checks["contract"]["coverage_after_auto"] = cov
    result = ds.write_result_json(os.path.join(output_dir, "result.json"),
                                  quality_checks=quality_checks, **full_fields, **common)

    # report
    contract_info = {"required": resolved["required"], "matched": resolved["matched"],
                     "missing": resolved["missing"], "ambiguous": resolved["ambiguous"]}
    report = _build_report(str(case.get("case_id")), tables, contract_info, [], 
                           datetime.datetime.now().isoformat(timespec="seconds"))
    with open(os.path.join(output_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write(report)

    # work artifacts: full analysis json + report copy
    with open(os.path.join(work_dir, "auto_analysis.json"), "w", encoding="utf-8") as f:
        json.dump(ds._to_jsonable({"tables": tables, "auto_summary": auto, "contract_resolution":
                                   {"matched": resolved["matched"], "ambiguous": resolved["ambiguous"], "missing": resolved["missing"]}}),
                  f, ensure_ascii=False, indent=2, allow_nan=False)
    with open(os.path.join(work_dir, "auto_report.md"), "w", encoding="utf-8") as f:
        f.write(report)

    # run.log
    log_path = os.path.join(output_dir, "run.log")
    if not os.path.exists(log_path):
        ds.write_run_log(log_path, [])
    ds.append_run_log(log_path, "python scripts/auto_analyze.py --input <input> --output <output> --work <work>",
                      returncode=0, duration_s=round(time.time() - t0, 2),
                      stdout=f"tables={len(tables)} figures={len(all_figures)} "
                             f"contract_matched={list(resolved['matched'].keys())} "
                             f"contract_missing={resolved['missing']}")
    summary = {
        "status": "ok", "case_id": case.get("case_id"), "output_dir": output_dir,
        "result_json": os.path.join(output_dir, "result.json"),
        "report_md": os.path.join(output_dir, "report.md"),
        "work_analysis_json": os.path.join(work_dir, "auto_analysis.json"),
        "n_tables": len([t for t in tables if not t.get("error")]),
        "read_errors": len(read_errors),
        "figures": len(all_figures),
        "required_fields": resolved["required"],
        "contract_matched": list(resolved["matched"].keys()),
        "contract_ambiguous": list(resolved["ambiguous"].keys()),
        "contract_missing": resolved["missing"],
        "elapsed_s": round(time.time() - t0, 2),
    }
    return summary


def _safe(v):
    return ds._to_jsonable(v)


def main(argv=None):
    ap = argparse.ArgumentParser(description="One-command exploratory scientific data analysis")
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", default=None)
    ap.add_argument("--work", default=None)
    ap.add_argument("--case", default=None)
    ap.add_argument("--task", default=None)
    args = ap.parse_args(argv)
    summary = run(args.input, args.output, args.work, args.case, args.task)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

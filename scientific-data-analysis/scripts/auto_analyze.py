#!/usr/bin/env python3
"""auto_analyze.py — OPTIONAL exploratory pass for one case (v1.4).

By default it writes ONLY into the work directory:
  <work>/auto_result.json, <work>/auto_report.md, <work>/auto_analysis.json,
  <work>/auto_figures/*, <work>/auto_run.log
and leaves /app/output/result.json untouched. Pass --commit to write the
partial exploratory deliverables into <output>/result.json, <output>/report.md
and <output>/figures/ instead (the agent still must refine task-specific
cleaning rules, targets and output_contract fields).

It never deletes rows and never modifies input data; cleaning findings are
reported as non-destructive previews/proposals. status is "partial" (or
"failed" when no table could be analysed). output_contract fields are filled
ONLY from a small, method-qualified auto_summary (e.g. knn_cv_accuracy,
logistic_test_accuracy, r_squared only when the OLS target is verified from
task.md); generic ambiguous metrics (bare accuracy, p_value, ...) are listed as
candidates for the agent instead of being guessed.

Usage
-----
    python /skills/weekly-skill/scripts/auto_analyze.py \
        --input /input --output /app/output --work /app/work [--commit] \
        [--max-rows 20000] [--fast]
    python .../auto_analyze.py --selftest
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import datasteps as ds  # noqa: E402
import run_case  # noqa: E402

DATA_EXTS = getattr(run_case, "DATA_EXTS", (
    ".csv", ".tsv", ".txt", ".tab", ".data", ".dat", ".xlsx", ".xls",
    ".sqlite", ".sqlite3", ".db", ".json", ".jsonl"))
CLS_HINTS = re.compile(
    r"(class|label|group|species|target|type|categor|cluster|grade|status|outcome|"
    r"类别|分类|分组|目标|标签|品种|组别)", re.I)
ID_HINTS = re.compile(r"(^id$|_id$|^idx$|index|sample|subject|patient|编号|样本|^key$)", re.I)
PAIR_RE = re.compile(r"^(.*?)[_\-\s]*(before|pre|baseline|after|post|followup|前|后)$", re.I)
BEFORE_TOKENS = {"before", "pre", "baseline", "前"}


def _slug(s):
    base = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(s)).strip("_")[:48] or "table"
    h = hashlib.md5(str(s).encode("utf-8")).hexdigest()[:8]
    return f"{base}_{h}"


def collect_tables(input_dir):
    """Read every tabular input; also report unsupported files and skipped empty tables."""
    tables, read_errors, skipped_unsupported, skipped_empty = [], [], [], []
    for info in ds.discover_inputs(input_dir):
        rel = info["path"]
        base = os.path.basename(rel).lower()
        if base in ("case.json", "task.md"):
            continue
        if info["ext"] not in DATA_EXTS:
            skipped_unsupported.append({"path": rel, "ext": info["ext"]})
            continue
        try:
            data, meta = ds.read_table(info["abs_path"])
        except Exception as e:
            read_errors.append({"path": rel, "ext": info["ext"], "error": f"{type(e).__name__}: {e}"})
            continue
        if isinstance(data, dict):
            for name, df in data.items():
                src = f"{rel}::{name}"
                if df is None or len(df) == 0 or getattr(df, "shape", (0, 0))[1] == 0:
                    skipped_empty.append(src)
                    continue
                tables.append((src, df, {
                    "format": meta.get("format"), "table": name, "sheet": name,
                    "sha256": info.get("sha256"), "warnings": meta.get("warnings", [])}))
        else:
            if data is None or len(data) == 0 or data.shape[1] == 0:
                skipped_empty.append(rel)
                continue
            tables.append((rel, data, {
                "format": meta.get("format"), "table": meta.get("table"),
                "sheet": meta.get("sheet"), "sha256": info.get("sha256"),
                "warnings": meta.get("warnings", [])}))
    return tables, read_errors, skipped_unsupported, skipped_empty


def _numeric_cols(df):
    out = []
    for c in df.columns:
        s = df[c]
        if ds._pd.api.types.is_numeric_dtype(s) and not ds._pd.api.types.is_bool_dtype(s):
            if s.notna().any() and s.nunique(dropna=True) > 1:
                out.append(c)
    return out


def _is_integer_like(s):
    vals = ds._pd.to_numeric(s, errors="coerce").dropna()
    try:
        return bool(((vals - vals.round()).abs() < 1e-9).all())
    except Exception:
        return False


def _categorical_cols(df, numeric, task_text=""):
    """Low-cardinality text columns + label-like numeric codes (name hint or task hint)."""
    out, numeric_candidates = [], []
    cls_kw = bool(re.search(r"classif|species|品种|分类|类别|聚类|cluster", task_text or "", re.I))
    for c in df.columns:
        s = df[c]
        if ds._pd.api.types.is_datetime64_any_dtype(s) or ds._pd.api.types.is_bool_dtype(s):
            continue
        k = int(s.nunique(dropna=True))
        if c in numeric:
            if 2 <= k <= 10 and _is_integer_like(s):
                if CLS_HINTS.search(str(c)):
                    out.append(c)
                elif cls_kw and k >= 3 and not ID_HINTS.search(str(c)):
                    numeric_candidates.append(c)
            continue
        if ID_HINTS.search(str(c)) and k >= max(10, int(0.5 * len(df))):
            continue
        if 2 <= k <= 12:
            out.append(c)
    if numeric_candidates:
        # only one, reasonably balanced 3..10-level code column is promoted when
        # task.md explicitly mentions classification/clustering
        def _balance(col):
            vc = df[col].value_counts(dropna=True)
            return float(vc.min()) / float(vc.max()) if len(vc) else 0.0
        best = sorted(numeric_candidates, key=lambda c: (-_balance(c), str(c)))[0]
        out.append(best)
    return out


def _mention_score(name, text):
    if not text:
        return 0.0
    txt = str(text).lower()
    if str(name).lower() in txt:
        return 1.0
    toks = [t for t in re.split(r"[^a-z0-9\u4e00-\u9fff]+", str(name).lower()) if len(t) >= 2]
    if not toks:
        return 0.0
    return sum(1 for t in toks if t in txt) / float(len(toks))


def _explicit_target(task_text, columns):
    """Find an explicitly named target in task.md (e.g. 'predict y from x', 'target: y')."""
    if not task_text:
        return None
    found = []
    # phrasing "regression of <target> on <predictors>" / "regress <target> on <predictors>"
    m = re.search(r"(?:regression|regress|model|fit)\s+(?:of\s+)?([A-Za-z0-9_\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff .()\-]*?)\s+(?:on|against|using)\b",
                  task_text, re.I)
    if m:
        phrase = m.group(1).strip().lower()
        toks = [t for t in re.split(r"[^a-z0-9\u4e00-\u9fff]+", phrase) if len(t) >= 3]
        matches = [str(c) for c in columns
                   if phrase and (phrase in str(c).lower()
                                  or any(t in str(c).lower() for t in toks))]
        if len(matches) == 1:
            return matches[0]
    for c in columns:
        c = str(c); esc = re.escape(c)
        pats = [
            rf"(?:predict|predicting|regress|model|estimate)\s+(?:the\s+)?[`'\"\[]?{esc}[`'\"\]]?\s+(?:from|using|with|on|against|by)\b",
            rf"(?:target|outcome|response|dependent)\s*(?:variable|column)?\s*(?:is|=|:|：)?\s*[`'\"\[]?{esc}[`'\"\]]?",
            rf"[`'\"\[]?{esc}[`'\"\]]?\s+(?:as\s+(?:the\s+)?)?(?:target|outcome|response|dependent)\b",
            rf"(?:预测|回归|因变量|目标变量|目标列)\s*(?:为|是|:|：)?\s*[`'\"\[]?{esc}[`'\"\]]?",
        ]
        if any(re.search(p, task_text, re.I) for p in pats):
            found.append(c)
    if len(found) == 1:
        return found[0]
    return None


def _choose_ols_target(task_text, numeric):
    """Return (target, verified). Verified requires an explicit task-text target,
    a unique textual mention, or only one numeric column."""
    if not numeric:
        return None, False
    if len(numeric) == 1:
        return numeric[0], True
    explicit = _explicit_target(task_text, numeric)
    if explicit is not None:
        return explicit, True
    scores = [(c, _mention_score(c, task_text)) for c in numeric]
    scores_sorted = sorted(scores, key=lambda x: -x[1])
    if scores_sorted[0][1] >= 0.5 and (len(scores_sorted) == 1 or scores_sorted[0][1] > scores_sorted[1][1]):
        return scores_sorted[0][0], True
    return numeric[-1], False


def _choose_cat_target(task_text, cats, df):
    if not cats:
        return None, False
    if len(cats) == 1:
        return cats[0], True
    explicit = _explicit_target(task_text, cats)
    if explicit is not None:
        return explicit, True
    scores = [(c, _mention_score(c, task_text)) for c in cats]
    scores_sorted = sorted(scores, key=lambda x: -x[1])
    if scores_sorted[0][1] >= 0.5 and scores_sorted[0][1] > scores_sorted[1][1]:
        return scores_sorted[0][0], True
    return cats[0], False


def _detect_paired_pairs(columns):
    groups = {}
    for c in columns:
        m = PAIR_RE.match(str(c).strip())
        if not m:
            continue
        stem = (m.group(1) or "value").strip("_- ").lower()
        side = "pre" if m.group(2).lower() in BEFORE_TOKENS else "post"
        groups.setdefault(stem, {})[side] = c
    return [(g["pre"], g["post"]) for g in groups.values() if "pre" in g and "post" in g]


def _rel(p, base):
    try:
        return os.path.relpath(p, base).replace("\\", "/")
    except Exception:
        return str(p)


def analyze_table(source, df, info, fig_dir, work_dir, base_dir, task_text="",
                  max_rows=20000, fast=False):
    """Explore one table. Never mutates df; cleaning findings are previews only."""
    table_id = _slug(source)
    res = {"source": source, "info": info, "n_rows": int(len(df)), "n_cols": int(df.shape[1]),
           "inventory": ds.inventory(df), "figures": [], "plot_data_csv": [],
           "errors": [], "warnings": []}
    if fig_dir:
        os.makedirs(fig_dir, exist_ok=True)
    work_df = df
    if max_rows and len(df) > int(max_rows):
        work_df = df.sample(n=int(max_rows), random_state=42).reset_index(drop=True)
        res["sampled_for_analysis"] = {"n_rows_full": int(len(df)), "n_rows_analyzed": int(len(work_df)),
                                       "random_state": 42,
                                       "note": "heavy exploratory steps use a deterministic sample; inventory/cleaning audit use full data"}
    numeric = _numeric_cols(work_df)
    cats = _categorical_cols(work_df, numeric, task_text)
    res["numeric_columns"] = [str(c) for c in numeric]
    res["categorical_columns"] = [str(c) for c in cats]

    # ---- non-destructive cleaning preview (no rows dropped, no values altered) ----
    try:
        key_cols = [c for c in df.columns
                    if ID_HINTS.search(str(c))
                    and df[c].nunique(dropna=False) >= max(2, int(0.5 * len(df)))]
        if not key_cols and len(df.columns) and df[df.columns[0]].nunique(dropna=False) == len(df):
            key_cols = [df.columns[0]]
        exact_dup = ds.duplicate_report(df, subset=None)
        key_dup = ds.duplicate_report(df, subset=key_cols) if key_cols else None
        miss = ds.missing_report(df)
        sent = ds.detect_sentinels(df)
        outs = ds.outlier_report(work_df, numeric[:15]) if numeric else {}
        proposed = []
        if exact_dup["n_extra_rows_if_keep_first"] > 0:
            proposed.append(f"exact duplicates: {exact_dup['n_extra_rows_if_keep_first']} extra rows; "
                            "if duplicates are accidental use CleanLedger.drop_duplicates(keep='first') and record reason")
        if key_dup and key_dup["n_extra_rows_if_keep_first"] > 0:
            proposed.append(f"duplicate keys on {key_dup['subset']}: {key_dup['n_extra_rows_if_keep_first']} extra rows; "
                            f"conflicting columns={list(key_dup['conflicting_columns'].keys())}; "
                            "decide merge/keep rule and record it in CleanLedger")
        miss_cols = [c for c, v in miss["per_column"].items() if v["n_missing"] > 0]
        if miss_cols:
            proposed.append(f"missing values in {len(miss_cols)} columns (total {miss['n_cells_missing']} cells); "
                            "choose drop/impute with a documented rule")
        if sent:
            proposed.append(f"sentinel candidates {sent}; confirm domain meaning before replacing with NaN")
        out_cols = [c for c, v in outs.items() if v["n_outliers"] > 0]
        if out_cols:
            proposed.append(f"IQR outlier candidates in {len(out_cols)} numeric columns; "
                            "flag/winsorize or exclude only with a domain justification")
        res["cleaning_preview"] = {
            "applied": False,
            "rule_note": "自动流程不修改数据；请用 CleanLedger 执行确认后的规则并把日志写入 changes",
            "exact_duplicates": exact_dup, "key_duplicates": key_dup,
            "candidate_key_columns": [str(c) for c in key_cols],
            "missing": miss, "sentinels": sent, "outliers_iqr": outs,
            "proposed_changes": proposed}
        res["sentinels"] = sent
    except Exception as e:
        res["errors"].append({"step": "cleaning_preview", "error": f"{type(e).__name__}: {e}"})

    if not numeric:
        res["warnings"].append("no numeric columns with variation; only inventory/cleaning preview produced")
        return res

    # descriptive
    try:
        res["descriptive"] = ds.describe_numeric(work_df, numeric[:30])
    except Exception as e:
        res["errors"].append({"step": "describe_numeric", "error": f"{type(e).__name__}: {e}"})

    # group comparisons (categorical x numeric), then BH-FDR across this table
    gc = {}
    for cat in cats[:2]:
        for val in numeric[:15]:
            if str(val) == str(cat):
                continue
            key = f"{cat}__{val}"
            try:
                gc[key] = ds.compare_groups(work_df, cat, val)
            except Exception as e:
                gc[key] = {"error": f"{type(e).__name__}: {e}", "group": str(cat), "value": str(val)}
    pkeys, pvals = [], []
    for key, r in gc.items():
        pv = r.get("p_value") if isinstance(r, dict) else None
        if isinstance(pv, (int, float)) and not (isinstance(pv, float) and math.isnan(pv)):
            pkeys.append(key); pvals.append(float(pv))
    if pvals:
        try:
            adj = ds._adjust_pvalues(ds._np.asarray(pvals, dtype=float), "fdr_bh")
            for key, q in zip(pkeys, adj):
                gc[key]["p_adjusted_bh_global"] = float(q)
                gc[key]["p_adjust_note"] = "BH-FDR across all valid group comparisons in this table"
        except Exception as e:
            res["errors"].append({"step": "bh_adjust", "error": str(e)})
    res["group_comparisons"] = gc
    if len(gc) > 1:
        res["warnings"].append(
            f"{len(gc)} group comparisons generated without a task-specific hypothesis; p values are "
            "exploratory — p_adjusted_bh_global gives a table-wide BH-FDR view, still verify the target comparison")

    # figures: limited to key exploratory views (2 distributions, 2 boxplots)
    def _track(p, suffix="_data.csv"):
        res["figures"].append(_rel(p, base_dir))
        res["plot_data_csv"].append(_rel(os.path.splitext(p)[0] + suffix, base_dir))

    if cats:
        for val in [v for v in numeric if str(v) != str(cats[0])][:2]:
            try:
                out = os.path.join(fig_dir, f"{table_id}__{_slug(cats[0])}__{_slug(val)}_box.png")
                _track(ds.plot_group_comparison(work_df, cats[0], val, out))
            except Exception as e:
                res["errors"].append({"step": f"plot_group_comparison:{cats[0]}:{val}", "error": str(e)})
    for val in numeric[:2]:
        try:
            out = os.path.join(fig_dir, f"{table_id}__{_slug(val)}_dist.png")
            _track(ds.plot_distribution(work_df, val, out))
        except Exception as e:
            res["errors"].append({"step": f"plot_distribution:{val}", "error": str(e)})

    # correlation (compact top pairs in result; full matrices kept in auto_analysis.json)
    if len(numeric) >= 2:
        try:
            corr = ds.correlation(work_df, numeric[:15], method="pearson", nan_policy="pairwise")
            cols = [str(c) for c in corr["r"].columns]
            r_df, p_df = corr["r"], corr["p_value"]
            lo_df, hi_df, n_df = corr["ci95_low"], corr["ci95_high"], corr["n_pairs"]
            pairs = []
            for i in range(len(cols)):
                for j in range(i + 1, len(cols)):
                    try:
                        rv = float(r_df.iloc[i, j])
                        if math.isnan(rv):
                            continue
                        pv = float(p_df.iloc[i, j])
                        pairs.append({"x": cols[i], "y": cols[j], "r": rv, "p": pv,
                                      "ci95": [float(lo_df.iloc[i, j]), float(hi_df.iloc[i, j])],
                                      "n": int(n_df.iloc[i, j])})
                    except Exception:
                        continue
            pairs.sort(key=lambda d: -abs(d["r"]))
            res["correlation"] = {"method": "pearson", "nan_policy": "pairwise", "n": int(corr["n"]),
                                  "columns": cols, "top_pairs": pairs[:8],
                                  "note": "full matrices are in work/auto_analysis.json and the heatmap CSVs"}
            res["_correlation_full"] = {
                "columns": cols, "r": r_df.values.tolist(), "p_value": p_df.values.tolist(),
                "ci95_low": lo_df.values.tolist(), "ci95_high": hi_df.values.tolist(),
                "n_pairs": n_df.values.tolist()}
            out = os.path.join(fig_dir, f"{table_id}__correlation_heatmap.png")
            p = ds.plot_correlation_heatmap(work_df, numeric[:15], out=out, method="pearson")
            res["figures"].append(_rel(p, base_dir))
            for suf in ("_corr_r.csv", "_corr_p.csv", "_corr_n.csv"):
                res["plot_data_csv"].append(_rel(os.path.splitext(p)[0] + suf, base_dir))
        except Exception as e:
            res["errors"].append({"step": "correlation", "error": f"{type(e).__name__}: {e}"})

    # OLS: target from task.md when uniquely mentioned; otherwise last numeric (UNVERIFIED)
    cls_target, cls_verified = _choose_cat_target(task_text, cats, work_df)
    cls_target = cls_target if cls_verified else None
    if len(numeric) >= 2:
        target, verified = _choose_ols_target(task_text, numeric)
        features = [f for f in numeric if str(f) != str(target)][:12]
        try:
            o = ds.ols(work_df, target, features)
            res["ols"] = {
                "note": ("target matched from task.md" if verified else
                         "UNVERIFIED exploratory target = last numeric column; confirm against task.md before "
                         "using r_squared/rmse in output_contract"),
                "target": str(target), "target_verified": bool(verified),
                "features": [str(f) for f in features], "result": o}
            out = os.path.join(fig_dir, f"{table_id}__residual_diagnostics.png")
            _track(ds.plot_residual_diagnostics(work_df, target, features, out))
        except Exception as e:
            res["errors"].append({"step": "ols", "error": f"{type(e).__name__}: {e}"})

    # classification: label-like target, stratified holdout + 5-fold CV + AUC/coefficients
    clf = {}
    for cat in cats[:2]:
        vc = work_df[cat].value_counts(dropna=True)
        if not (2 <= len(vc) <= 10) or int(vc.min()) < 2:
            continue
        feats = [f for f in numeric if str(f) != str(cat)][:15]
        if not feats:
            continue
        try:
            logit = ds.train_test_evaluate_classifier(work_df, cat, feats, method="logistic",
                                                      test_size=0.2, random_state=42)
            knn_tt = ds.train_test_evaluate_classifier(work_df, cat, feats, method="knn",
                                                       k=5, test_size=0.2, random_state=42)
            knn_cv = ds.cross_validate_classifier(work_df, cat, feats, method="knn",
                                                  k=5, folds=5, random_state=42)
            entry = {"target": str(cat), "features": [str(f) for f in feats],
                     "logistic_test": logit, "knn_test": knn_tt, "knn_cv": knn_cv}
            out = os.path.join(fig_dir, f"{table_id}__confusion__{_slug(cat)}.png")
            entry["confusion_figure"] = _rel(ds.plot_confusion_matrix(logit, out), base_dir)
            if logit.get("roc_auc") is not None and logit.get("test_probabilities"):
                roc_out = os.path.join(fig_dir, f"{table_id}__roc__{_slug(cat)}.png")
                roc = ds.plot_roc_curve(logit["test_labels"], logit["test_probabilities"], roc_out,
                                        pos_label=logit.get("roc_auc_positive_label"))
                entry["roc_figure"] = _rel(roc_out, base_dir)
            clf[str(cat)] = entry
        except Exception as e:
            res["errors"].append({"step": f"classification:{cat}", "error": f"{type(e).__name__}: {e}"})
    if clf:
        res["classification"] = clf

    # paired comparisons when before/after style column pairs are detected
    pairs = _detect_paired_pairs(list(work_df.columns))
    if pairs:
        pc = {}
        for b, a in pairs:
            try:
                pc[f"{b}__vs__{a}"] = ds.compare_paired(work_df, b, a)
            except Exception as e:
                pc[f"{b}__vs__{a}"] = {"error": f"{type(e).__name__}: {e}"}
        res["paired_comparisons"] = pc

    # clustering: k chosen by max silhouette, plus cluster profile and PCA plot
    if len(numeric) >= 2:
        non_label = [c for c in numeric if str(c) not in [str(x) for x in cats]]
        feats = (non_label if len(non_label) >= 2 else numeric)[:8]
        try:
            n_complete = int(work_df[feats].dropna().shape[0])
            k_max = max(2, min(6, n_complete // 10 if n_complete >= 40 else 4))
            if n_complete >= 6 and k_max >= 2:
                curve = ds.elbow_curve(work_df, feats, k_range=range(2, k_max + 1),
                                       random_state=42, n_init=(2 if fast else 3))
                valid = [c for c in curve if c.get("silhouette") is not None]
                best = max(valid, key=lambda c: c["silhouette"]) if valid else curve[0]
                km = ds.kmeans(work_df, feats, n_clusters=best["k"], random_state=42,
                               n_init=(2 if fast else 10))
                labels_path = os.path.join(work_dir, f"{table_id}__cluster_labels_k{best['k']}.csv")
                labels_df = work_df[[c for c in [work_df.columns[0]] if c in work_df.columns]].copy()
                labels_df["cluster"] = km["labels"]
                labels_df.to_csv(labels_path, index=False)
                entry = {"note": "exploratory KMeans; k chosen by maximum silhouette in k_range",
                         "features": [str(f) for f in feats], "k_range": list(range(2, k_max + 1)),
                         "elbow_curve": curve, "best_k": int(best["k"]),
                         "best_silhouette": best.get("silhouette"),
                         "inertia": km["inertia"], "silhouette": km["silhouette"],
                         "cluster_sizes": km["cluster_sizes"],
                         "centroids_original": km["centroids_original"],
                         "labels_csv": _rel(labels_path, work_dir), "labels_note": km["labels_note"]}
                try:
                    entry["profile"] = ds.cluster_profile(work_df, km["labels"], feats)
                except Exception as e:
                    res["errors"].append({"step": "cluster_profile", "error": f"{type(e).__name__}: {e}"})
                out = os.path.join(fig_dir, f"{table_id}__kmeans_elbow.png")
                _track(ds.plot_elbow_curve(curve, out))
                if not fast and len(feats) >= 2 and n_complete >= 6:
                    try:
                        pca_out = os.path.join(fig_dir, f"{table_id}__pca.png")
                        entry["pca"] = ds.plot_pca(work_df[feats], feats, pca_out)
                        res["figures"].append(_rel(pca_out, base_dir))
                        res["plot_data_csv"].append(_rel(os.path.splitext(pca_out)[0] + "_data.csv", base_dir))
                    except Exception as e:
                        res["errors"].append({"step": "plot_pca", "error": f"{type(e).__name__}: {e}"})
                res["clustering"] = entry
        except Exception as e:
            res["errors"].append({"step": "clustering", "error": f"{type(e).__name__}: {e}"})
    return res


def _build_report(case_id, tables, contract_info, cleaning_info, generated_at, commit):
    lines = [f"# Auto exploratory report — `{case_id}`", "",
             f"- generated_at: {generated_at}",
             f"- mode: {'committed to output' if commit else 'work-only (not written to output)'}",
             "- 本文由 `scripts/auto_analyze.py` 自动生成，属于**探索性部分结果**（status=partial）：",
             "  所有数字来自同一份结果 JSON/图底层 CSV；任务特定结论、清洗规则与 output_contract 需 Agent 核对后更新。", "",
             "## 1. 输入与盘点", ""]
    for t in tables:
        src = t["source"]
        if t.get("error"):
            lines.append(f"- `{src}`: 未分析 — {t['error']}")
            continue
        lines.append(f"### `{src}` — {t['n_rows']} 行 × {t['n_cols']} 列")
        inv = t.get("inventory", {})
        lines.append(f"- 重复行: {inv.get('n_duplicate_rows')}；缺失单元格总数: {inv.get('n_missing_total')}；"
                     f"数值列: {len(t.get('numeric_columns', []))}；类别候选列: {t.get('categorical_columns', [])}")
        if t.get("sampled_for_analysis"):
            lines.append(f"- 分析抽样: {t['sampled_for_analysis']}")
        cp = t.get("cleaning_preview")
        if cp:
            lines.append(f"- 清洗预览（未修改数据）：精确重复额外行={cp['exact_duplicates']['n_extra_rows_if_keep_first']}；"
                         f"候选键={cp.get('candidate_key_columns')}；缺失列数={sum(1 for v in cp['missing']['per_column'].values() if v['n_missing'] > 0)}；"
                         f"哨兵候选={cp.get('sentinels')}")
            for p in cp.get("proposed_changes", []):
                lines.append(f"  - 建议规则：{p}")
        if t.get("errors"):
            lines.append(f"- 自动步骤错误: `{t['errors']}`")
    if cleaning_info.get("skipped_unsupported") or cleaning_info.get("skipped_empty"):
        lines.append(f"- 跳过的不支持文件: {cleaning_info.get('skipped_unsupported')}；空表/空 sheet: {cleaning_info.get('skipped_empty')}")
    lines += ["", "## 2. 描述统计（摘要）", ""]
    for t in tables:
        if t.get("error") or "descriptive" not in t:
            continue
        lines.append(f"### `{t['source']}`")
        lines += ["| 变量 | n | 缺失 | mean | sd | median | IQR | 95% CI |", "|---|---|---|---|---|---|---|---|"]
        for c, d in t["descriptive"]["columns"].items():
            ci = (f"[{d['ci95_low']:.3g}, {d['ci95_high']:.3g}]" if d.get("ci95_low") is not None else "NA")
            mean = f"{d['mean']:.4g}" if d.get("mean") is not None else "NA"
            sd = f"{d['sd']:.4g}" if d.get("sd") is not None else "NA"
            med = f"{d['median']:.4g}" if d.get("median") is not None else "NA"
            iqr = (f"{d['q3'] - d['q1']:.4g}" if d.get("q1") is not None else "NA")
            lines.append(f"| {c} | {d['n']} | {d['n_missing']} | {mean} | {sd} | {med} | {iqr} | {ci} |")
    lines += ["", "## 3. 分组比较（探索性；含表内 BH-FDR 校正列）", ""]
    for t in tables:
        if t.get("error"):
            continue
        for key, r in (t.get("group_comparisons") or {}).items():
            if "error" in r:
                lines.append(f"- `{t['source']}` / {key}: 未完成 — {r['error']}")
                continue
            q = r.get("p_adjusted_bh_global")
            qtxt = f"BH q={q:.4g}" if isinstance(q, (int, float)) else "BH q=NA"
            lines.append(f"- `{t['source']}` / {key}: {r.get('method')}，p={r.get('p_value'):.4g}，{qtxt}，"
                         f"效应量={r.get('effect_size')} ({r.get('effect_size_name')})，"
                         f"前提 normal={r.get('assumptions', {}).get('normal')}, "
                         f"equal_variance={r.get('assumptions', {}).get('equal_variance')}")
        for key, r in (t.get("paired_comparisons") or {}).items():
            if not isinstance(r, dict) or "error" in r:
                lines.append(f"- `{t['source']}` / 配对 {key}: 未完成 — {r.get('error') if isinstance(r, dict) else r}")
            else:
                lines.append(f"- `{t['source']}` / 配对 {key}: {r.get('method')}，p={r.get('p_value'):.4g}，"
                             f"差值均值={r.get('mean_diff_after_minus_before')}，n_pairs={r.get('n_pairs')}")
    lines += ["", "## 4. 相关结构（Pearson，pairwise；Top 对）", ""]
    for t in tables:
        c = t.get("correlation")
        if not c:
            continue
        lines.append(f"- `{t['source']}`: n={c['n']}，列={c['columns']}")
        for pr in c.get("top_pairs", [])[:5]:
            ci = pr.get("ci95") or [None, None]
            lines.append(f"  - {pr['x']} ↔ {pr['y']}: r={pr['r']:.3f}, p={pr['p']:.3g}, "
                         f"95% CI [{ci[0]:.3f}, {ci[1]:.3f}], n={pr['n']}")
    lines += ["", "## 5. 回归诊断（OLS，探索性目标）", ""]
    for t in tables:
        o = t.get("ols")
        if not o:
            continue
        r = o["result"]; dg = r["diagnostics"]
        lines.append(f"- `{t['source']}`：target=`{o['target']}`（verified={o.get('target_verified')}），"
                     f"features={o['features']}，n={r['n']}，R²={r['r_squared']:.4f}，"
                     f"adjusted R²={r['adjusted_r_squared']:.4f}，RMSE={r.get('rmse'):.4g}")
        lines.append(f"  - 诊断：Shapiro p={dg.get('residual_shapiro_p')}, DW={dg.get('durbin_watson')}, "
                     f"Breusch-Pagan p={dg.get('breusch_pagan_p')}, max VIF={dg.get('max_vif')}, "
                     f"cond={dg.get('condition_number')}")
        for nte in dg.get("interpretation", []):
            lines.append(f"  - 结论提示：{nte}")
    lines += ["", "## 6. 分类（分层留出 + 5 折 CV）", ""]
    for t in tables:
        clf = t.get("classification")
        if not clf:
            continue
        for cat, m in clf.items():
            lt = m["logistic_test"]; cv = m["knn_cv"]
            auc = lt.get("roc_auc")
            aucs = f", AUC={auc:.4f}" if isinstance(auc, (int, float)) else ""
            lines.append(f"- `{t['source']}` / target=`{cat}`：逻辑回归留出 accuracy={lt['accuracy']:.4f}、"
                         f"macro F1={lt['macro_f1']:.4f}{aucs}（n_test={lt['n_test']}）；"
                         f"k-NN 5 折 CV accuracy={cv['accuracy_mean']:.4f}±{cv['accuracy_sd']:.4f}、"
                         f"macro F1={cv['macro_f1_mean']:.4f}")
            lines.append(f"  - 混淆矩阵（行=真实，列=预测，labels={lt['labels']}）: `{lt['confusion_matrix']}`")
            lines.append("  - 注意：裸 `accuracy` 有留出/交叉验证多个口径，自动结果不自动回填该字段；请按任务定义选择。")
    lines += ["", "## 7. 聚类（探索性 KMeans，肘部法 + 轮廓系数）", ""]
    for t in tables:
        c = t.get("clustering")
        if not c:
            continue
        lines.append(f"- `{t['source']}`：features={c['features']}，best k={c['best_k']}，"
                     f"silhouette={c['best_silhouette']:.4f}，inertia={c['inertia']:.4g}，"
                     f"cluster_sizes={c['cluster_sizes']}")
        if c.get("pca"):
            lines.append(f"  - PCA：解释方差={c['pca'].get('explained_variance_ratio')}，"
                         f"累计={c['pca'].get('cumulative_explained'):.3f}")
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
        lines.append(f"- 自动回填（仅方法限定/已验证口径）: {list(contract_info.get('matched', {}).keys())}")
        lines.append(f"- 仍需人工核对/填写: {contract_info.get('missing', [])}")
        if contract_info.get("candidates_not_auto_filled"):
            lines.append(f"- 候选值（未自动选择，需按任务口径确认）: `{contract_info['candidates_not_auto_filled']}`")
    else:
        lines.append("- 未从 case.json/task.md 解析到 output_contract；请人工提取必需字段并回填。")
    lines += ["- 自动结果是可选起步工具；请核对清洗规则、目标变量、检验选择与报告数字，再写最终 "
              "`/app/output/result.json`（`status` 按完成情况设为 `success`/`partial`）。", ""]
    return "\n".join(lines)


def run(input_dir, output_dir=None, work_dir=None, case_path=None, task_path=None,
        commit=False, max_rows=20000, fast=False):
    t0 = time.time()
    input_dir = os.path.abspath(input_dir)
    work_dir = os.path.abspath(work_dir or os.path.join(os.getcwd(), "work"))
    output_dir = os.path.abspath(output_dir or os.path.join(os.getcwd(), "output"))
    os.makedirs(work_dir, exist_ok=True)
    if commit:
        os.makedirs(output_dir, exist_ok=True)
        base_dir = output_dir
        fig_dir = os.path.join(output_dir, "figures")
    else:
        base_dir = work_dir
        fig_dir = os.path.join(work_dir, "auto_figures")
    os.makedirs(fig_dir, exist_ok=True)
    bootstrap_out = output_dir if commit else os.path.join(work_dir, "_bootstrap")

    boot = run_case.bootstrap(input_dir, bootstrap_out, work_dir, case_path, task_path)
    case_path = case_path or run_case._find_first(input_dir, ["case.json"])
    task_file = task_path or run_case._find_first(input_dir, ["task.md"])
    case = None
    if case_path and os.path.exists(case_path):
        try:
            case = ds.load_case(case_path)
        except Exception as e:
            print(f"[auto_analyze] warn: load_case failed: {e}", file=sys.stderr)
    if case is None:
        case = {"case_id": boot["case_id"], "required_fields": boot.get("required_fields", []),
                "output_contract": {}, "raw": {}, "path": case_path}
    task_text = ""
    if task_file and os.path.exists(task_file):
        with open(task_file, "r", encoding="utf-8-sig", errors="replace") as f:
            task_text = f.read()
    elif case.get("task"):
        task_text = str(case["task"])

    collected, read_errors, skipped_unsupported, skipped_empty = collect_tables(input_dir)
    tables = []
    for source, df, info in collected:
        try:
            tables.append(analyze_table(source, df, info, fig_dir, work_dir, base_dir,
                                        task_text=task_text, max_rows=max_rows, fast=fast))
        except Exception as e:
            tables.append({"source": source, "error": f"{type(e).__name__}: {e}",
                           "n_rows": int(len(df)), "n_cols": int(df.shape[1])})
    for err in read_errors:
        tables.append({"source": err["path"], "error": err["error"]})
    ok_tables = [t for t in tables if not t.get("error")]

    # ---- auto_summary: safe structural keys + method-qualified metrics only ----
    auto = {}
    group_flat, clf_records, ols_records, cluster_records = [], [], [], []
    for t in ok_tables:
        for key, r in (t.get("group_comparisons") or {}).items():
            if isinstance(r, dict) and "error" not in r:
                group_flat.append((t["source"], key, r))
        for cat, m in (t.get("classification") or {}).items():
            if "logistic_test" in m:
                clf_records.append((t["source"], cat, m))
        if t.get("ols"):
            ols_records.append((t["source"], t["ols"]))
        if t.get("clustering"):
            cluster_records.append((t["source"], t["clustering"]))
    if len(ok_tables) == 1:
        t0_ = ok_tables[0]
        inv = t0_["inventory"]
        auto.update({"n_rows": t0_["n_rows"], "n_columns": t0_["n_cols"],
                     "n_duplicate_rows": inv.get("n_duplicate_rows"),
                     "n_missing_total": inv.get("n_missing_total"),
                     "numeric_column_count": len(t0_.get("numeric_columns", [])),
                     "sentinel_columns": sorted((t0_.get("sentinels") or {}).keys())})
    if len(ols_records) == 1:
        _, ols = ols_records[0]
        o = ols["result"]
        if ols.get("target_verified"):
            auto.update({"r_squared": o["r_squared"],
                         "adjusted_r_squared": o["adjusted_r_squared"],
                         "rmse": o.get("rmse"), "mae": o.get("mae"),
                         "ols_n": o["n"], "ols_target": ols["target"],
                         "ols_residual_se": o.get("residual_se")})
        else:
            auto.update({"ols_target_inferred": ols["target"]})
    if len(clf_records) == 1:
        _, cat, m = clf_records[0]
        lt, kt, cv = m["logistic_test"], m["knn_test"], m["knn_cv"]
        # NOTE: no bare accuracy/macro_f1/weighted_f1 here: holdout vs CV are
        # different estimands. Use method-qualified names so contract matching
        # only fills a field that literally names the method.
        auto.update({
            "classification_target": cat,
            "logistic_test_accuracy": lt["accuracy"],
            "logistic_test_macro_f1": lt["macro_f1"],
            "logistic_test_weighted_f1": lt["weighted_f1"],
            "knn_test_accuracy": kt["accuracy"],
            "knn_test_macro_f1": kt["macro_f1"],
            "knn_cv_accuracy": cv["accuracy_mean"],
            "knn_cv_accuracy_sd": cv["accuracy_sd"],
            "knn_cv_macro_f1": cv["macro_f1_mean"],
            "n_test": lt["n_test"], "n_train": lt["n_train"]})
        if lt.get("roc_auc") is not None:
            auto["logistic_test_roc_auc"] = lt["roc_auc"]
    if len(group_flat) == 1:
        _, key, r = group_flat[0]
        auto.update({"group_test_p_value": r.get("p_value"),
                     "group_test_method": r.get("method"),
                     "group_test_statistic": r.get("statistic"),
                     "group_test_effect_size": r.get("effect_size"),
                     "group_test_effect_size_name": r.get("effect_size_name"),
                     "group_variable": r.get("group"),
                     "value_variable": r.get("value"),
                     "group_comparison": key})
        if r.get("p_adjusted_bh_global") is not None:
            auto["group_test_p_adjusted_bh"] = r.get("p_adjusted_bh_global")
    if len(cluster_records) == 1:
        _, c = cluster_records[0]
        auto.update({"n_clusters": c["best_k"], "silhouette": c["best_silhouette"],
                     "inertia": c["inertia"]})

    # ---- assemble result ----
    all_figures, all_plot_csv, input_sha = [], [], {}
    for t in ok_tables:
        all_figures.extend(t.get("figures", []))
        all_plot_csv.extend(t.get("plot_data_csv", []))
        sha = (t.get("info") or {}).get("sha256")
        src_file = t["source"].split("::")[0]
        if sha and src_file not in input_sha:
            input_sha[src_file] = sha
    status = "partial" if ok_tables else "failed"
    compact_tables = {}
    for t in tables:
        if t.get("error"):
            compact_tables[t["source"]] = {"source": t["source"], "error": t.get("error"),
                                           "n_rows": t.get("n_rows"), "n_cols": t.get("n_cols")}
        else:
            compact_tables[t["source"]] = {k: v for k, v in t.items()
                                           if k not in ("source", "_correlation_full")}
    main_results = {
        "tables": compact_tables,
        "auto_summary": auto,
        "auto_mode": "optional exploratory pass; cleaning/targets/contract require task-specific verification",
    }
    notes_items = [
        "auto_analyze.py 是可选探索流程：未删除任何行、未把哨兵值自动当缺失；清洗建议见各表 cleaning_preview，"
        "请用 CleanLedger 执行确认后的规则并写入 changes。",
        "分组比较为探索性并给出表内 BH-FDR 校正列；正式结论需按 task.md 的目标比较重跑并记录多重校正方法。",
        "OLS 目标优先从 task.md 唯一匹配，匹配不到时默认最后一个数值列并标记 target_verified=false，"
        "此时不会自动回填 r_squared/rmse 等字段；分类目标同理，裸 accuracy 等通用字段不会自动回填。",
    ]
    if skipped_unsupported:
        notes_items.append(f"存在不支持格式的输入文件（未读取）：{skipped_unsupported}")
    if skipped_empty:
        notes_items.append(f"发现空表/空 sheet（已跳过）：{skipped_empty}")
    if read_errors:
        notes_items.append(f"部分输入文件读取失败，见 quality_checks.read_errors：{read_errors}")
    if len(ok_tables) == 0:
        notes_items.append("没有可分析的数据表，status=failed；请检查输入格式/空表/读取错误。")
    uncertainty = {"items": [
        "自动结果是探索性部分结果（status=partial/failed），任务特定假设与输出契约需 Agent 复核。",
        "缺失值采用按分析可用样本（pairwise/complete-case）处理，未做填补；样本量随分析变化，见各项 n。",
        "未校正的探索性比较可能产生假阳性；正式结论请按 SKILL.md 的 correction 参数重跑目标比较。",
        "自动流程未修改数据，清洗预览中的重复/缺失/异常/哨兵计数仅作为规则决策依据。",
    ]}
    quality_checks = {
        "auto_pass": True, "committed": bool(commit),
        "rows_by_table": {t["source"]: t.get("n_rows") for t in tables},
        "read_errors": read_errors, "skipped_unsupported": skipped_unsupported,
        "skipped_empty": skipped_empty,
        "contract": {"required": ds.output_contract_fields(case)},
        "table_step_errors": {t["source"]: t.get("errors") for t in ok_tables if t.get("errors")},
    }
    temp_result = {"case_id": case.get("case_id"), "status": status, "main_results": main_results}
    resolved = ds.resolve_contract_fields(case, temp_result, scope="auto_summary")
    full_search = ds.resolve_contract_fields(case, temp_result)
    candidates = {}
    for f in resolved["missing"]:
        if f in full_search.get("ambiguous", {}):
            candidates[f] = full_search["ambiguous"][f]["candidates"]
        elif f in full_search.get("matched", {}):
            m = full_search["matched"][f]
            candidates[f] = [{"path": m.get("path") or m.get("paths"), "value": _safe(m.get("value")),
                              "note": "found outside auto_summary or via generic name; not auto-filled"}]
    fixed_keys = {"case_id", "status", "main_results", "evidence", "quality_checks",
                  "uncertainty", "changes", "notes", "provenance"}
    values = {k: v for k, v in resolved["values"].items() if k not in fixed_keys}
    quality_checks["contract"].update({
        "auto_matched": {k: {"path": v.get("path") or v.get("paths"), "value": _safe(v.get("value"))}
                         for k, v in resolved["matched"].items()},
        "ambiguous": resolved["ambiguous"],
        "missing_after_auto": resolved["missing"],
        "candidates_not_auto_filled": candidates,
    })
    notes = {"items": notes_items}
    if resolved["missing"]:
        notes["items"].append(f"以下 output_contract 字段未能自动匹配，需人工填写：{resolved['missing']}")
    if resolved["ambiguous"]:
        notes["items"].append(f"以下字段存在多个候选值（未自动选择）：{list(resolved['ambiguous'].keys())}")
    evidence = {
        "files_used": sorted({t["source"].split("::")[0] for t in ok_tables}),
        "input_sha256": input_sha,
        "scripts": ["scripts/auto_analyze.py", "scripts/run_case.py", "scripts/datasteps.py"],
        "figures": all_figures, "plot_data_csv": all_plot_csv,
        "inventory": _rel(os.path.join(work_dir, "00_inventory.md"), base_dir),
        "log": "run.log" if commit else "auto_run.log",
        "work_analysis_json": _rel(os.path.join(work_dir, "auto_analysis.json"), base_dir),
    }
    provenance = ds.build_provenance(
        input_paths=[d["abs_path"] for d in ds.discover_inputs(input_dir, hash_files=False)
                     if d["ext"] in DATA_EXTS and os.path.basename(d["path"]).lower() not in ("case.json", "task.md")],
        command="python scripts/auto_analyze.py " + ("--commit " if commit else "") +
                f"--input {input_dir} --output {output_dir} --work {work_dir}",
        seeds=[42], extra={"auto_analyze_generated_at": datetime.datetime.now().isoformat(timespec="seconds")})
    common = dict(case_id=case.get("case_id"), status=status, main_results=main_results,
                  evidence=evidence, uncertainty=uncertainty, changes=[], notes=notes,
                  provenance=provenance)
    target_dir = output_dir if commit else work_dir
    result_name = "result.json" if commit else "auto_result.json"
    report_name = "report.md" if commit else "auto_report.md"
    result_path = os.path.join(target_dir, result_name)
    report_path = os.path.join(target_dir, report_name)
    first = ds.write_result_json(result_path, quality_checks=quality_checks, **values, **common)
    cov = ds.check_result_coverage(first, case)
    quality_checks["contract"]["coverage_after_auto"] = cov
    ds.write_result_json(result_path, quality_checks=quality_checks, **values, **common)

    contract_info = {"required": resolved["required"], "matched": resolved["matched"],
                     "missing": resolved["missing"], "ambiguous": resolved["ambiguous"],
                     "candidates_not_auto_filled": candidates}
    cleaning_info = {"skipped_unsupported": skipped_unsupported, "skipped_empty": skipped_empty}
    report = _build_report(str(case.get("case_id")), tables, contract_info, cleaning_info,
                           datetime.datetime.now().isoformat(timespec="seconds"), commit)
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report)

    # work artifacts: full analysis (including correlation matrices) + report copy
    with open(os.path.join(work_dir, "auto_analysis.json"), "w", encoding="utf-8") as f:
        json.dump(ds._to_jsonable({
            "tables": tables, "auto_summary": auto,
            "contract_resolution": {"matched": resolved["matched"], "ambiguous": resolved["ambiguous"],
                                    "missing": resolved["missing"], "candidates": candidates}}),
            f, ensure_ascii=False, indent=2, allow_nan=False)
    with open(os.path.join(work_dir, "auto_report.md"), "w", encoding="utf-8") as f:
        f.write(report)

    log_path = os.path.join(target_dir, "run.log") if commit else os.path.join(work_dir, "auto_run.log")
    if not os.path.exists(log_path):
        ds.write_run_log(log_path, [])
    ds.append_run_log(log_path,
                      "python scripts/auto_analyze.py " + ("--commit " if commit else "") +
                      "--input <input> --output <output> --work <work>",
                      returncode=0, duration_s=round(time.time() - t0, 2),
                      stdout=f"tables={len(ok_tables)} figures={len(all_figures)} "
                             f"contract_matched={list(resolved['matched'].keys())} "
                             f"contract_missing={resolved['missing']}")
    summary = {
        "status": "ok" if ok_tables else "no_tables", "case_id": case.get("case_id"),
        "committed": bool(commit), "output_dir": output_dir, "work_dir": work_dir,
        "result_json": result_path, "report_md": report_path,
        "work_analysis_json": os.path.join(work_dir, "auto_analysis.json"),
        "n_tables": len(ok_tables), "read_errors": len(read_errors),
        "skipped_unsupported": len(skipped_unsupported), "skipped_empty": len(skipped_empty),
        "figures": len(all_figures), "required_fields": resolved["required"],
        "contract_matched": list(resolved["matched"].keys()),
        "contract_ambiguous": list(resolved["ambiguous"].keys()),
        "contract_missing": resolved["missing"], "elapsed_s": round(time.time() - t0, 2),
    }
    return summary


def _safe(v):
    return ds._to_jsonable(v)


def selftest():
    """Smoke test auto_analyze on a tiny synthetic case (cleaning preview, target verification, contract)."""
    import uuid
    td = os.path.join(os.getcwd(), f"auto_selftest_{uuid.uuid4().hex[:8]}")
    os.makedirs(td, exist_ok=True)
    try:
        inp = os.path.join(td, "input"); out = os.path.join(td, "output"); work = os.path.join(td, "work")
        os.makedirs(inp, exist_ok=True)
        n = 24
        rows = ["id,x,z,y,grp"]
        for i in range(n):
            x = i + 1.0; z = (i % 5) + 1.0
            y = 2.0 * x + 0.5 * z + (i % 3) * 0.1
            rows.append(f"S{i:02d},{x},{z},{y:.4f},{'A' if i % 2 == 0 else 'B'}")
        rows.append("S00,-999,3,10.0,A")  # duplicate id/key conflict + sentinel
        with open(os.path.join(inp, "data.csv"), "w", encoding="utf-8") as f:
            f.write("\n".join(rows) + "\n")
        with open(os.path.join(inp, "task.md"), "w", encoding="utf-8") as f:
            f.write("# Task\nPredict y from x and z. Report r2 and n_rows.\n")
        with open(os.path.join(inp, "case.json"), "w", encoding="utf-8") as f:
            json.dump({"case_id": "auto_selftest",
                       "output_contract": {"r2": "float", "n_rows": "int", "accuracy": "float"}}, f)
        # work-only mode must not touch output
        s1 = run(inp, out, work, commit=False)
        ok1 = (s1["committed"] is False and os.path.exists(s1["result_json"])
               and not os.path.exists(os.path.join(out, "result.json")))
        # commit mode writes partial result.json + report, verified r2 auto-filled, bare accuracy NOT filled
        s2 = run(inp, out, work, commit=True)
        rp = os.path.join(out, "result.json")
        res = json.load(open(rp, encoding="utf-8"))
        ok2 = (s2["committed"] is True and res["status"] == "partial"
               and "r2" in res and "n_rows" in res and "accuracy" not in res
               and res["main_results"]["tables"][next(iter(res["main_results"]["tables"]))]
               ["cleaning_preview"]["applied"] is False
               and res["provenance"]["datasteps_version"] == ds.__version__
               and os.path.exists(os.path.join(out, "report.md")))
        # unsupported-only input -> failed status, no silent empty partial
        inp2 = os.path.join(td, "input2"); out2 = os.path.join(td, "out2"); work2 = os.path.join(td, "work2")
        os.makedirs(inp2, exist_ok=True)
        open(os.path.join(inp2, "x.xyz"), "wb").write(b"not a table")
        s3 = run(inp2, out2, work2, commit=True)
        r3 = json.load(open(os.path.join(out2, "result.json"), encoding="utf-8"))
        ok3 = (s3["status"] == "no_tables" and r3["status"] == "failed"
               and len(r3["quality_checks"]["skipped_unsupported"]) >= 1)
        ok = bool(ok1 and ok2 and ok3)
        print(f"[{'PASS' if ok1 else 'FAIL'}] work_only_default | "
              f"[{'PASS' if ok2 else 'FAIL'}] commit_partial_contract | "
              f"[{'PASS' if ok3 else 'FAIL'}] unsupported_failed")
        print("auto_analyze selftest:", "PASS" if ok else "FAIL")
        if not ok:
            raise RuntimeError("auto_analyze selftest failed")
        return {"work_only": ok1, "commit_contract": ok2, "unsupported": ok3}
    finally:
        shutil.rmtree(td, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Optional exploratory scientific data analysis pass")
    ap.add_argument("--input", default=None)
    ap.add_argument("--output", default=None)
    ap.add_argument("--work", default=None)
    ap.add_argument("--case", default=None)
    ap.add_argument("--task", default=None)
    ap.add_argument("--commit", action="store_true",
                    help="write partial result.json/report.md into output (default: work-only)")
    ap.add_argument("--max-rows", type=int, default=20000,
                    help="deterministic sample cap for heavy exploratory steps (0=no cap)")
    ap.add_argument("--fast", action="store_true", help="fewer n_init/PCA steps for speed")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        selftest()
        return
    if not args.input:
        ap.error("--input is required unless --selftest is used")
    summary = run(args.input, args.output, args.work, args.case, args.task,
                  commit=args.commit, max_rows=args.max_rows, fast=args.fast)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

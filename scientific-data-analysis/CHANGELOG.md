# Changelog

## v1.4 — 2026-12-21

### Changed (subtraction + safer defaults)
- `SKILL.md` slimmed from ~15 KB to ~9.6 KB: single recommended main path (`run_case.py` + primitives); API table/references trimmed; exception table compressed.
- `scripts/auto_analyze.py` is now **optional and work-only by default** (`<work>/auto_result.json`, `auto_report.md`, `auto_analysis.json`, `auto_figures/`); `--commit` explicitly writes partial deliverables to `<output>/result.json`, `report.md`, `figures/`. Added `--max-rows` (deterministic sample cap, default 20000) and `--fast`.
- Conservative contract auto-fill: `auto_summary` now contains only structural keys and **method-qualified** metrics (`logistic_test_accuracy`, `knn_cv_accuracy`, ...); bare `accuracy`/`macro_f1`/`weighted_f1`/`p_value`/`test_method` are no longer auto-filled. `resolve_contract_fields(..., scope="auto_summary", use_aliases=True)` restricts matching; candidates are listed in `quality_checks.contract.candidates_not_auto_filled`.
- `auto_analyze.py` selects the OLS target from task.md explicit phrasing (`regress X on ...`, `predict y from ...`, `target:`, Chinese 预测/回归/因变量) or a unique textual mention; unverified falls back to the last numeric column with `target_verified=false` and does **not** auto-fill `r_squared`/`rmse`. Label-like numeric codes require a name hint or classification keywords in task.md.
- Compact auto `result.json`: correlation matrices moved to `work/auto_analysis.json` + heatmap CSVs; result keeps top-pair summaries. Mixed 3-table run: 139 KB vs 224 KB, 20 figures vs 33, 3.85 s.

### Added
- `duplicate_report` (duplicate groups, conflicting columns, examples), `missing_report` (per-column, complete rows, top patterns, optional by-group), `outlier_report`, `coerce_datetime`, `encode_categorical`, `convert_units`/`check_units` (length/mass/volume/time/temperature).
- Strict `check_schema(..., units=..., actual_units=...)`: categorical rejects numeric unless `allow_numeric`; min/max/allowed_values/unique violations and unit mismatches.
- `compare_groups`/`_adjust_pvalues` support Benjamini-Hochberg `fdr_bh`; auto group comparisons add table-wide `p_adjusted_bh_global`.
- Classification extras: ROC-AUC (binary / macro OvR), standardized logistic coefficients, test probabilities/labels; CV `roc_auc_mean/sd`; `plot_roc_curve`.
- `cluster_profile` (n / mean / sd / 95% CI per cluster), `pca_transform`, `plot_pca`; auto adds profile + PCA plot.
- `plot_scatter(show_trend=True)` (linear fit + Pearson annotation), `plot_time_series`.
- OLS `diagnostics["interpretation"]` text hints (normality/autocorrelation/heteroscedasticity/VIF/condition number).
- Auto non-destructive `cleaning_preview` per table (exact/key duplicates with conflict columns, missing summary, sentinels, IQR outlier counts, `proposed_changes`); never mutates data. Paired before/after auto detection; auto skipped/unsupported/empty tracking and `status="failed"` when no table can be analysed.
- `validate_result_schema` (called by `write_result_json`), `build_provenance` (input SHA256, dependency versions, seeds, command); auto/example/benchmark provenance now includes dependency versions and seeds.
- `read_table` optional `.parquet/.feather/.ods/.sav/.dta` with clear engine errors; nested JSON flattening (`pd.json_normalize` paths) and record-list/dict recursion.
- `examples/smoke_test.py` (selftest + auto selftest + run_example + benchmark), `auto_analyze.py --selftest` (3 scenarios); selftest expanded to **49 checks**.

### Fixed
- `sqlite_query`: URL-encode absolute path in read-only URI (spaces/`?`/`#` safe); reject `PRAGMA ...=...` assignments.
- `auto_analyze.py` no longer silently returns empty partial for unsupported-only inputs (now `status="failed"`, `skipped_unsupported`); skips empty sheets and records them; `result.json` size/figures capped; duplicate PCA call fixed.
- `examples/run_example.py` and `benchmark_demo.py` accept `--output DIR`; provenance version updated to 1.4.0.
- CJK font fallback warns once when Chinese labels are drawn without any CJK font.

## v1.3 — 2026-12-16

### Added
- `scripts/auto_analyze.py`: one-command exploratory pipeline (Phase 0–5) producing honest `status="partial"` deliverables in 1–5 s: inventory, descriptive stats, group comparisons (assumption-checked), correlation + CI, exploratory OLS diagnostics, classification with CV, clustering (elbow + silhouette), figures with sidecar CSVs, partial `result.json`, auto `report.md`, `auto_analysis.json`, run.log entry.
- `sqlite_query(path, sql, params=None)`: read-only SELECT/WITH/PRAGMA/EXPLAIN query helper returning `(DataFrame, meta)` with SQL text and row count; writes rejected.
- `describe_numeric(df, columns=None)`: numeric descriptive stats with missing counts and 95% CI.
- `resolve_contract_fields(case, result)`: tries to fill output_contract fields from existing results by unique key match or safe synonyms (`r2→r_squared`, `pval→p_value`, …); reports ambiguous/missing fields; never invents values.
- `read_table` supports `.json`/`.jsonl` record tables; `run_case.py` supports `.data/.dat/.tab` and `.json` inputs; `auto_analyze.py` skips empty Excel sheets while inventory retains them.
- OLS now reports `rmse` and `mae`; `auto_analyze.py` fills `auto_summary` only with unambiguous, clearly named primary values.
- Numeric group codes (e.g. Wine class 1/2/3) are recognised as categorical targets in the exploratory pipeline; classification features exclude the target column and clustering excludes label-like codes.
- Selftest expanded to 33 checks (added sqlite_query + read-only guard, describe_numeric, resolve_contract_fields, JSON table read).

### Fixed
- Exploratory pipeline no longer compares a numeric categorical code with itself, no longer includes the classification target among its features, and skips empty sheets.

## v1.2 — 2026-12-15

### Added (statistics & modeling)
- `compare_paired(df, before, after)`: paired t / Wilcoxon signed-rank with Shapiro on differences, effect size (`cohen_dz` / `rank_biserial_r`) and 95% CI.
- `categorical_association(df, row, col)`: chi-square (Fisher exact for 2×2 with expected < 5) + Cramér's V + contingency table.
- `correlation(..., nan_policy="pairwise"|"listwise")`: 95% CI (Fisher z) and per-pair `n_pairs`.
- `ols(...)["diagnostics"]`: residual Shapiro-Wilk, Durbin-Watson, Breusch-Pagan LM test, per-feature VIF, condition number.
- Post-hoc pairwise details: mean/median difference, 95% CI, Cohen's d or rank-biserial r.
- Classification: `stratified_split`, `train_test_evaluate_classifier` (k-NN / one-vs-rest logistic regression), `cross_validate_classifier` (stratified k-fold), `classification_metrics` (accuracy, confusion matrix, per-class P/R/F1, macro/weighted F1).
- Clustering: `standardize`, `kmeans` (k-means++ / n_init, deterministic seed, silhouette, centroids), `silhouette_score`, `elbow_curve`.

### Added (data handling & evidence)
- `run_case.py` bootstrap: `discover_inputs` (file SHA256 + preview), `load_case` (case.json + sibling task.md), output_contract extraction from dict/list/wrapper objects and task.md text (JSON block or bullets), per-table inventory, `00_inventory.md/json`, `result_skeleton.json` (not a result), run.log header.
- `first_table`, `profile_tables`, `detect_sentinels`, `check_schema`, `merge_with_report`.
- `CleanLedger.replace_values`, `winsorize`, `flag_outliers`; `filter_rows(reset_index=False)` preserves original row indices for traceability.
- Plot sidecar data CSVs (`<stem>_data.csv`, `_corr_r/_corr_p/_corr_n.csv`, `_confusion.csv`); new plots: `plot_residual_diagnostics`, `plot_qq`, `plot_confusion_matrix`, `plot_elbow_curve`; CJK font fallback.
- `write_result_json(..., provenance=...)`; `write_run_log` accepts captured stdout/stderr/returncode/duration; `append_run_log`; `file_sha256`.
- `check_result_coverage` now returns `contract_defined`/`required_count`/`note` and never reports complete for an empty contract.
- Selftest expanded from 11 to 28 checks; full synthetic `examples/example_case` + `examples/run_example.py`; local benchmark `examples/benchmark_demo.py` + `examples/benchmark_result.json`.
- `LICENSE` (MIT), `CHANGELOG.md`, enriched `templates/report.md` (10 sections), `templates/checklist.md`, `templates/result_schema.json`.

### Fixed
- `_save_fig` crashed with `FileNotFoundError` on relative filenames (`os.makedirs("")`).
- Single-sheet Excel / single-table SQLite now return a DataFrame (multi-table returns dict; use `first_table`).
- Encoding detection order now `utf-8-sig → utf-8 → gbk → cp1252 → latin-1` (single-byte fallbacks last).
- Delimiter detection uses `csv.reader` so commas inside quoted fields are not misread.
- Malformed CSV rows: lenient retry (`on_bad_lines="skip"`) with readable error if still failing.
- `plot_scatter` keeps missing group labels (`dropna=False`); correlation heatmap can save sidecar CSVs.

## v1.1

- Added pandas-3 StringDtype handling in `coerce_numeric` (only ≥90% numeric-like columns).
- Recursive strict-JSON conversion (`NaN/Inf → null`).
- Implemented Holm correction, Tukey HSD post-hoc with fallback; documented and tested.
- Cleaning ledger records `removed_row_indices`; plots annotate n.
- `render_report` raises on missing placeholders; OLS rejects non-numeric features and flags rank deficiency.
- `sqlite_schema`, `load_case`, `output_contract_fields`, `check_result_coverage`, `--selftest`.

## v1.0

- Initial Skill: seven-phase pipeline, `datasteps.py` primitives (read/inventory/ledger/group comparison/correlation/OLS/plots/report/result.json), references, templates, minimal example.

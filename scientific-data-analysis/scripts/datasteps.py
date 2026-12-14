"""datasteps.py — deterministic, dependency-safe primitives for multistep
scientific data analysis.

Design goals
------------
* One auditable function per error-prone step (read, inventory, clean, test, plot,
  report, result.json), so an agent does not hand-roll statistics it can get wrong.
* Every cleaning operation records its rule and its effect on row counts / columns
  (the "cleaning ledger") — no silent data loss.
* Only uses the preinstalled scientific stack (numpy, pandas, scipy, matplotlib)
  plus the standard library (sqlite3). Imports are defensive and produce clear
  errors when a dependency is missing.

Usage
-----
    import sys; sys.path.insert(0, "/skills/weekly-skill/scripts")
    import datasteps as ds
    df, meta = ds.read_table("/input/data.csv")
    inv = ds.inventory(df)
    led = ds.CleanLedger(df)
    led.drop_duplicates(subset=["id"], keep="first", reason="dedup by primary key")
    clean = led.df
    res = ds.compare_groups(clean, group="species", value="petal_length")
    ds.write_result_json("/app/output/result.json", case_id="...", status="success",
                         main_results=res, evidence={}, quality_checks={},
                         uncertainty={}, changes=led.log, notes={})
"""

from __future__ import annotations

import io
import json
import os
import re
import sqlite3
import sys
from dataclasses import dataclass, field

# --- dependency-safe imports -------------------------------------------------
try:
    import numpy as _np
except Exception as _e:  # pragma: no cover
    _np = None
    _NP_ERR = str(_e)

try:
    import pandas as _pd
except Exception as _e:  # pragma: no cover
    _pd = None
    _PD_ERR = str(_e)

try:
    from scipy import stats as _stats
except Exception as _e:  # pragma: no cover
    _stats = None
    _STATS_ERR = str(_e)

try:
    import matplotlib
    matplotlib.use("Agg")  # headless; must precede pyplot import
    import matplotlib.pyplot as _plt
except Exception as _e:  # pragma: no cover
    _plt = None
    _PLT_ERR = str(_e)


def _require(name):
    if name == "numpy" and _np is None:
        raise ImportError(f"numpy unavailable: {_NP_ERR}")
    if name == "pandas" and _pd is None:
        raise ImportError(f"pandas unavailable: {_PD_ERR}")
    if name == "scipy" and _stats is None:
        raise ImportError(f"scipy unavailable: {_STATS_ERR}")
    if name == "matplotlib" and _plt is None:
        raise ImportError(f"matplotlib unavailable: {_PLT_ERR}")


def dependency_versions() -> dict:
    """Return installed versions of the scientific stack (for run.log)."""
    out = {"python": sys.version.split()[0]}
    for name, mod in [("numpy", _np), ("pandas", _pd)]:
        out[name] = getattr(mod, "__version__", "missing") if mod is not None else "missing"
    if _stats is not None:
        # _stats is scipy.stats; walk up to the scipy package for its version
        parent = sys.modules.get("scipy")
        out["scipy"] = getattr(parent, "__version__", "unknown") if parent else "unknown"
    else:
        out["scipy"] = "missing"
    if _plt is not None:
        parent = sys.modules.get("matplotlib")
        out["matplotlib"] = getattr(parent, "__version__", "unknown") if parent else "unknown"
    else:
        out["matplotlib"] = "missing"
    return out


# ---------------------------------------------------------------------------
# Reading tables
# ---------------------------------------------------------------------------

_ENCODINGS = ("utf-8-sig", "utf-8", "latin-1", "cp1252", "gbk")
_DELIMS = (",", "\t", ";", "|")


def detect_encoding(path: str) -> str:
    """Return the first encoding that decodes cleanly, else 'latin-1'."""
    raw = open(path, "rb").read(64 * 1024)
    for enc in _ENCODINGS:
        try:
            raw.decode(enc)
            return enc
        except (UnicodeDecodeError, LookupError):
            continue
    return "latin-1"


def detect_delimiter(text: str) -> str:
    """Pick the delimiter that yields a consistent column count over sample lines."""
    lines = [ln for ln in text.splitlines()[:20] if ln.strip()]
    if not lines:
        return ","
    best, best_score = ",", -1
    for d in _DELIMS:
        counts = [len(ln.split(d)) for ln in lines]
        # score: most common count's frequency, penalize single-column
        most = max(set(counts), key=counts.count)
        score = counts.count(most)
        if score > best_score:
            best, best_score = d, score
    return best


def _read_csv_like(path: str, delimiter: str, encoding: str):
    _require("pandas")
    # Sniff whether the first line is a header: header if ALL first-line cells are
    # non-numeric AND at least one second-line cell is numeric. This keeps data
    # files whose first row contains a categorical column (e.g. iris.data) intact.
    with open(path, "r", encoding=encoding, errors="replace") as f:
        first = f.readline().rstrip("\n")
        second = f.readline().rstrip("\n")
    c1 = [c.strip() for c in first.split(delimiter)]
    c2 = [c.strip() for c in second.split(delimiter)]
    first_all_nonnum = bool(c1) and all(not _is_numberlike(c) for c in c1 if c)
    second_has_num = any(_is_numberlike(c) for c in c2 if c)
    has_header = first_all_nonnum and second_has_num
    df = _pd.read_csv(path, sep=delimiter, encoding=encoding, header=0 if has_header else None)
    if not has_header:
        df.columns = [f"col_{i}" for i in range(df.shape[1])]
    return df


def _is_numberlike(s: str) -> bool:
    s = s.strip()
    if not s:
        return False
    try:
        float(s)
        return True
    except ValueError:
        return False


def _numeric_like_ratio(s, sample=200):
    """Fraction of non-null unique values (first `sample`) that parse as numbers."""
    vals = [str(x).strip() for x in s.dropna().unique()[:sample]]
    if not vals:
        return 0.0
    return sum(1 for v in vals if _is_numberlike(v)) / len(vals)


def sqlite_schema(path: str) -> dict:
    """Introspect a SQLite database: table names and per-column type/notnull/pk.

    Supports the database-field checkpoint (field names, types, primary keys).
    Raises RuntimeError with a clear message when the file cannot be opened.
    """
    _require("pandas")
    if not os.path.exists(path):
        raise FileNotFoundError(f"file not found: {path}")
    try:
        con = sqlite3.connect(path)
    except sqlite3.Error as e:
        raise RuntimeError(f"sqlite connection failed for {path}: {e}") from e
    try:
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
            "ORDER BY name").fetchall()]
        columns = {}
        for t in tables:
            info = con.execute(f'PRAGMA table_info("{t}")').fetchall()
            columns[t] = [{"name": r[1], "type": r[2],
                           "notnull": bool(r[3]), "pk": bool(r[5])} for r in info]
        return {"tables": tables, "columns": columns}
    except sqlite3.Error as e:
        raise RuntimeError(f"sqlite schema read failed for {path}: {e}") from e
    finally:
        con.close()


def read_table(path: str):
    """Read a CSV/TSV/Excel/SQLite file into (data, meta).

    Returns
    -------
    data : DataFrame, or dict[str, DataFrame] for multi-table sources (SQLite, multi-sheet Excel)
    meta : dict with 'format', 'encoding', 'delimiter', 'tables' / 'sheets', 'shape'
    """
    _require("pandas")
    if not os.path.exists(path):
        raise FileNotFoundError(f"file not found: {path}")
    ext = os.path.splitext(path)[1].lower()

    if ext in (".sqlite", ".sqlite3", ".db"):
        sch = sqlite_schema(path)
        tables = sch["tables"]
        out, errors = {}, {}
        try:
            con = sqlite3.connect(path)
        except sqlite3.Error as e:
            raise RuntimeError(f"sqlite connection failed for {path}: {e}") from e
        try:
            for t in tables:
                try:
                    out[t] = _pd.read_sql_query(f'SELECT * FROM "{t}"', con)
                except Exception as e:  # keep reading other tables, record the failure
                    out[t] = _pd.DataFrame()
                    errors[t] = str(e)
                    print(f"[datasteps] warn: failed to read sqlite table {t}: {e}", file=sys.stderr)
        finally:
            con.close()
        meta = {"format": "sqlite", "tables": tables, "schema": sch["columns"],
                "shape": {t: d.shape for t, d in out.items()}}
        if errors:
            meta["errors"] = errors
        return out, meta

    if ext in (".xlsx", ".xls"):
        try:
            sheets = _pd.read_excel(path, sheet_name=None)
        except ImportError as e:
            hint = "xlrd>=2.0.1" if ext == ".xls" else "openpyxl"
            raise RuntimeError(
                f"Cannot read {ext} file: {e}. Install the missing Excel engine "
                f"({hint}), or convert the file to CSV and re-read."
            ) from e
        return sheets, {"format": ext, "sheets": list(sheets.keys()),
                        "shape": {s: d.shape for s, d in sheets.items()}}

    # plain text
    encoding = detect_encoding(path)
    with open(path, "r", encoding=encoding, errors="replace") as f:
        text = f.read()
    delim = detect_delimiter(text)
    df = _read_csv_like(path, delim, encoding)
    return df, {"format": ext or "text", "encoding": encoding, "delimiter": delim,
                "shape": df.shape}


# ---------------------------------------------------------------------------
# Inventory
# ---------------------------------------------------------------------------

def inventory(df):
    """Per-column audit: dtype, missing, unique, kind, examples.

    Also flags columns that are stored as text but look numeric (a common
    type-confusion failure: numeric values read as strings), and reports the
    number of fully duplicated rows.
    """
    _require("pandas")
    rows = []
    for c in df.columns:
        s = df[c]
        n_missing = int(s.isna().sum())
        n_unique = int(s.nunique(dropna=True))
        numeric_like = None
        if _pd.api.types.is_numeric_dtype(s):
            kind = "numeric"
        elif _pd.api.types.is_datetime64_any_dtype(s):
            kind = "datetime"
        else:
            kind = "categorical"
            vals = [str(x).strip() for x in s.dropna().unique()[:200]]
            if vals:
                numeric_like = round(_numeric_like_ratio(s), 3)
        examples = [str(x) for x in s.dropna().unique()[:5]]
        rows.append({
            "column": str(c),
            "dtype": str(s.dtype),
            "kind": kind,
            "n_missing": n_missing,
            "pct_missing": round(100.0 * n_missing / max(len(s), 1), 2),
            "n_unique": n_unique,
            "numeric_like_ratio": numeric_like,
            "likely_numeric_text": bool(numeric_like is not None and numeric_like >= 0.9),
            "examples": examples,
        })
    n_dup = int(df.duplicated().sum())
    return {"columns": rows, "shape": list(df.shape), "n_rows": len(df),
            "n_duplicate_rows": n_dup,
            "pct_duplicate_rows": round(100.0 * n_dup / max(len(df), 1), 2)}


# ---------------------------------------------------------------------------
# Cleaning ledger
# ---------------------------------------------------------------------------

@dataclass
class CleanLedger:
    """Wrap a DataFrame and record every mutation (rule + row/column impact)."""

    df: object
    log: list = field(default_factory=list)
    _original_rows: int = 0
    _original_cols: list = field(default_factory=list)

    def __post_init__(self):
        self._original_rows = len(self.df)
        self._original_cols = list(self.df.columns)

    def _record(self, op, reason, before, affected_cols=None, extra=None,
                before_index=None):
        entry = {
            "op": op,
            "reason": reason,
            "rows_before": int(before),
            "rows_after": int(len(self.df)),
            "rows_removed": int(before - len(self.df)),
            "columns_affected": affected_cols or [],
        }
        if before_index is not None:
            kept = set(self.df.index)
            removed = [x for x in before_index if x not in kept]
            entry["removed_row_indices"] = [str(x) for x in removed[:50]]
            entry["n_removed_indices"] = len(removed)
            if len(removed) > 50:
                entry["removed_row_indices_truncated"] = True
        entry.update(extra or {})
        self.log.append(entry)
        return self

    def drop_duplicates(self, subset=None, keep="first", reason="deduplicate"):
        _require("pandas")
        before = len(self.df)
        before_idx = list(self.df.index)
        self.df = self.df.drop_duplicates(subset=subset, keep=keep)
        return self._record("drop_duplicates", reason, before,
                            affected_cols=list(subset) if subset else list(self.df.columns),
                            extra={"keep": keep}, before_index=before_idx)

    def dropna(self, subset=None, how="any", reason="drop rows with missing values"):
        _require("pandas")
        before = len(self.df)
        before_idx = list(self.df.index)
        self.df = self.df.dropna(subset=subset, how=how)
        return self._record("dropna", reason, before,
                            affected_cols=list(subset) if subset else list(self.df.columns),
                            extra={"how": how}, before_index=before_idx)

    def fillna(self, value, columns=None, reason="impute missing values"):
        _require("pandas")
        before = len(self.df)
        cols = list(columns) if columns else list(self.df.columns)
        self.df[cols] = self.df[cols].fillna(value)
        return self._record("fillna", reason, before, affected_cols=cols,
                            extra={"value": str(value)})

    def coerce_numeric(self, columns=None, reason="coerce non-numeric to numeric"):
        """Convert numeric-looking text columns to numeric.

        When `columns` is None, only object columns whose values are >=90%
        numeric-like are converted — real categorical columns are left alone
        instead of being silently turned into NaN.
        """
        _require("pandas")
        before = len(self.df)
        if columns:
            cols = list(columns)
        else:
            # pandas 3.x stores text as StringDtype (not object), so test for
            # "text-like" rather than is_object_dtype.
            def _textlike(s):
                return (not _pd.api.types.is_numeric_dtype(s)
                        and not _pd.api.types.is_datetime64_any_dtype(s)
                        and not _pd.api.types.is_bool_dtype(s))
            cols = [c for c in self.df.columns
                    if _textlike(self.df[c]) and _numeric_like_ratio(self.df[c]) >= 0.9]
        coerced = {}
        for c in cols:
            s = self.df[c]
            n_before = int(s.isna().sum())
            self.df[c] = _pd.to_numeric(s, errors="coerce")
            n_after = int(self.df[c].isna().sum())
            coerced[c] = int(n_after - n_before)
        return self._record("coerce_numeric", reason, before, affected_cols=cols,
                            extra={"coerced_to_nan": coerced})

    def drop_outliers(self, column, method="iqr", k=1.5, reason="remove outliers"):
        _require("pandas")
        before = len(self.df)
        before_idx = list(self.df.index)
        mask = detect_outliers(self.df[column], method=method, k=k)
        n_hit = int(mask.sum())
        self.df = self.df[~mask]
        return self._record("drop_outliers", reason, before, affected_cols=[column],
                            extra={"method": method, "k": k, "n_outliers": n_hit},
                            before_index=before_idx)

    def rename_columns(self, mapping, reason="align field names"):
        _require("pandas")
        self.df = self.df.rename(columns=mapping)
        return self._record("rename_columns", reason, len(self.df),
                            affected_cols=list(mapping.keys()),
                            extra={"mapping": mapping})

    def filter_rows(self, mask, reason="filter rows"):
        _require("pandas")
        before = len(self.df)
        before_idx = list(self.df.index)
        self.df = self.df[mask].reset_index(drop=True)
        return self._record("filter_rows", reason, before,
                            affected_cols=[], extra={"rows_kept": int(len(self.df))},
                            before_index=before_idx)

    def summary(self) -> dict:
        return {
            "original_rows": self._original_rows,
            "final_rows": len(self.df),
            "rows_removed_total": int(self._original_rows - len(self.df)),
            "pct_rows_retained": round(
                100.0 * len(self.df) / self._original_rows, 2) if self._original_rows else None,
            "original_columns": self._original_cols,
            "final_columns": list(self.df.columns),
            "n_operations": len(self.log),
            "log": self.log,
        }


def detect_outliers(s, method="iqr", k=1.5):
    """Return a boolean mask marking outliers (True = outlier)."""
    _require("numpy")
    x = _np.asarray(s, dtype=float)
    x = x[~_np.isnan(x)]
    if len(x) < 4:
        return _np.zeros(len(s), dtype=bool)
    if method == "iqr":
        q1, q3 = _np.percentile(x, [25, 75])
        iqr = q3 - q1
        lo, hi = q1 - k * iqr, q3 + k * iqr
        return (s < lo) | (s > hi)
    if method == "zscore":
        mu, sd = _np.mean(x), _np.std(x)
        if sd == 0:
            return _np.zeros(len(s), dtype=bool)
        z = _np.abs((_np.asarray(s, dtype=float) - mu) / sd)
        return z > k
    if method == "mad":
        med = _np.median(x)
        mad = _np.median(_np.abs(x - med))
        if mad == 0:
            return _np.zeros(len(s), dtype=bool)
        z = 0.6745 * (_np.asarray(s, dtype=float) - med) / mad
        return _np.abs(z) > k
    raise ValueError(f"unknown outlier method: {method}")


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

def _drop_na_pair(df, group, value):
    """Return (group_series, numeric_value_series) with missing values removed.

    Coerce the value column to numeric FIRST, then drop rows that are missing or
    non-numeric; otherwise a non-numeric string that becomes NaN after coercion
    would stay in the series and poison means with NaN.
    """
    _require("pandas")
    for col in (group, value):
        if col not in df.columns:
            raise ValueError(f"column {col!r} not found; available columns: {list(df.columns)}")
    sub = df[[group, value]].copy()
    sub[value] = _pd.to_numeric(sub[value], errors="coerce")
    sub = sub.dropna(subset=[group, value])
    return sub[group], sub[value]


def describe_groups(df, group, value):
    """Descriptive statistics per group (n, mean, sd, median, IQR, min, max, CI95)."""
    _require("pandas")
    _require("scipy")
    _require("numpy")
    g, v = _drop_na_pair(df, group, value)
    out = {}
    for name, s in v.groupby(g):
        x = _np.asarray(s, dtype=float)
        n = len(x)
        mean = float(_np.mean(x)) if n else None
        sd = float(_np.std(x, ddof=1)) if n > 1 else None
        lo, hi = None, None
        if n >= 2 and sd is not None:
            t = _stats.t.ppf(0.975, df=n - 1)
            se = sd / _np.sqrt(n)
            lo, hi = float(mean - t * se), float(mean + t * se)
        out[str(name)] = {
            "n": n,
            "mean": mean,
            "sd": sd,
            "median": float(_np.median(x)) if n else None,
            "q1": float(_np.percentile(x, 25)) if n else None,
            "q3": float(_np.percentile(x, 75)) if n else None,
            "min": float(_np.min(x)) if n else None,
            "max": float(_np.max(x)) if n else None,
            "ci95_low": lo,
            "ci95_high": hi,
        }
    return out


def compare_groups(df, group, value, alpha=0.05, correction="bonferroni"):
    """Compare a numeric value across groups with assumption checks.

    Chooses the test from the data: normality (Shapiro-Wilk per group) and
    homogeneity of variance (Levene) decide parametric vs non-parametric, and
    two-group vs multi-group decide t-test vs ANOVA. Returns a structured dict.
    """
    _require("pandas")
    _require("scipy")
    _require("numpy")
    g, v = _drop_na_pair(df, group, value)
    g_str = g.astype(str)  # string labels so numeric class codes and names behave the same
    names = sorted(g_str.unique())
    k = len(names)
    if k < 2:
        raise ValueError(f"compare_groups needs >=2 groups, got {k}")

    desc = describe_groups(df, group, value)
    groups = {n: _np.asarray(v[g_str == n], dtype=float) for n in names}

    # assumption checks (guarded: constant columns or tiny groups make the tests undefined)
    normal = {}
    for n in names:
        x = groups[n]
        p_norm = None
        if 3 <= len(x) <= 5000 and float(_np.nanstd(x)) > 0:
            try:
                p_norm = float(_stats.shapiro(x).pvalue)
            except Exception:
                p_norm = None
        normal[n] = p_norm
    all_normal = all(p is None or p > alpha for p in normal.values())
    lev_p = None
    try:
        if all(len(groups[n]) >= 2 for n in names):
            lev_p = float(_stats.levene(*[groups[n] for n in names]).pvalue)
    except Exception:
        lev_p = None
    homoscedastic = lev_p is None or lev_p > alpha

    result = {
        "group": str(group),
        "value": str(value),
        "alpha": alpha,
        "n_groups": k,
        "groups": desc,
        "normality_p": normal,
        "levene_p": lev_p,
        "assumptions": {"normal": bool(all_normal), "equal_variance": bool(homoscedastic)},
    }

    if k == 2:
        a, b = names[0], names[1]
        xa, xb = groups[a], groups[b]
        n1, n2 = len(xa), len(xb)
        if all_normal:
            if homoscedastic:
                t, p = _stats.ttest_ind(xa, xb, equal_var=True)
                method = "Student t-test (equal variance)"
            else:
                t, p = _stats.ttest_ind(xa, xb, equal_var=False)
                method = "Welch t-test (unequal variance)"
            # Cohen's d (pooled sd)
            sp = _np.sqrt(((n1 - 1) * _np.var(xa, ddof=1) + (n2 - 1) * _np.var(xb, ddof=1)) / (n1 + n2 - 2))
            d = float((_np.mean(xa) - _np.mean(xb)) / sp) if sp > 0 else None
            result.update({"method": method, "statistic": float(t), "p_value": float(p),
                           "effect_size": d, "effect_size_name": "cohen_d"})
        else:
            u, p = _stats.mannwhitneyu(xa, xb, alternative="two-sided")
            r = float(1 - 2 * u / (n1 * n2))  # rank-biserial
            result.update({"method": "Mann-Whitney U (non-parametric)", "statistic": float(u),
                           "p_value": float(p), "effect_size": r, "effect_size_name": "rank_biserial_r"})
        result["groups_tested"] = [a, b]
    else:
        if all_normal and homoscedastic:
            F, p = _stats.f_oneway(*[groups[n] for n in names])
            method = "one-way ANOVA"
            grand = _np.concatenate([groups[n] for n in names])
            gm = _np.mean(grand)
            ss_between = sum(len(groups[n]) * (_np.mean(groups[n]) - gm) ** 2 for n in names)
            ss_total = float(_np.sum((grand - gm) ** 2))
            eta2 = float(ss_between / ss_total) if ss_total > 0 else None
            result.update({"method": method, "statistic": float(F), "p_value": float(p),
                           "effect_size": eta2, "effect_size_name": "eta_squared"})
            post = _posthoc_parametric(groups, names, correction)
        else:
            H, p = _stats.kruskal(*[groups[n] for n in names])
            method = "Kruskal-Wallis (non-parametric)"
            n = sum(len(groups[n]) for n in names)
            eps2 = float(H / ((n ** 2 - 1) / (n + 1))) if n > 1 else None
            result.update({"method": method, "statistic": float(H), "p_value": float(p),
                           "effect_size": eps2, "effect_size_name": "epsilon_squared"})
            post = _posthoc_mannwhitney(groups, names, correction)
        result["posthoc"] = post
    result["conclusion"] = _conclusion(result, alpha)
    return result


def _conclusion(result, alpha):
    p = result.get("p_value")
    if p is None:
        return "no test performed"
    if p < alpha:
        return f"significant difference (p={p:.4g} < {alpha})"
    return f"no significant difference (p={p:.4g} >= {alpha})"


def _adjust_pvalues(pvals, method="bonferroni"):
    """Multiple-comparison adjustment over a family of m p-values.

    Supports 'bonferroni', 'holm' (step-down), and 'none'. Returns an array.
    """
    _require("numpy")
    p = _np.asarray(pvals, dtype=float)
    m = len(p)
    if m == 0 or method in (None, "none"):
        return p
    if method == "holm":
        order = _np.argsort(p)
        adj = _np.empty(m)
        running = 0.0
        for rank, idx in enumerate(order):
            val = (m - rank) * p[idx]
            running = max(running, val)
            adj[idx] = min(1.0, running)
        return adj
    if method == "bonferroni":
        return _np.minimum(1.0, p * m)
    raise ValueError(f"unknown correction: {method!r} (use 'bonferroni', 'holm', or 'none')")


def _pairs(names):
    return [(i, j) for i in range(len(names)) for j in range(i + 1, len(names))]


def _posthoc_parametric(groups, names, correction):
    """Pairwise post-hoc after ANOVA: Tukey HSD when scipy provides it, else
    Student t pairwise with the requested p-value adjustment."""
    _require("scipy")
    out = []
    pairs = _pairs(names)
    # Prefer Tukey HSD (controls family-wise error directly)
    if hasattr(_stats, "tukey_hsd"):
        try:
            tk = _stats.tukey_hsd(*[groups[n] for n in names])
            for i, j in pairs:
                p = float(tk.pvalue[i, j])
                out.append({"pair": [names[i], names[j]],
                            "statistic": float(tk.statistic[i, j]),
                            "p_value": p, "p_adjusted": p, "adjustment": "tukey_hsd"})
            return out
        except Exception:
            pass
    raw = []
    stats_ = []
    for i, j in pairs:
        t, p = _stats.ttest_ind(groups[names[i]], groups[names[j]], equal_var=True)
        stats_.append(float(t))
        raw.append(float(p))
    adj = _adjust_pvalues(raw, correction)
    for (i, j), t, p, pa in zip(pairs, stats_, raw, adj):
        out.append({"pair": [names[i], names[j]], "statistic": t,
                    "p_value": p, "p_adjusted": float(pa), "adjustment": correction})
    return out


def _posthoc_mannwhitney(groups, names, correction):
    _require("scipy")
    out = []
    pairs = _pairs(names)
    raw = []
    stats_ = []
    for i, j in pairs:
        u, p = _stats.mannwhitneyu(groups[names[i]], groups[names[j]], alternative="two-sided")
        stats_.append(float(u))
        raw.append(float(p))
    adj = _adjust_pvalues(raw, correction)
    for (i, j), u, p, pa in zip(pairs, stats_, raw, adj):
        out.append({"pair": [names[i], names[j]], "statistic": u,
                    "p_value": p, "p_adjusted": float(pa), "adjustment": correction})
    return out


def correlation(df, columns=None, method="pearson"):
    """Pairwise correlation matrix with p-values (Pearson or Spearman)."""
    _require("pandas")
    _require("scipy")
    cols = list(columns) if columns else [c for c in df.columns if _pd.api.types.is_numeric_dtype(df[c])]
    sub = df[cols].apply(_pd.to_numeric, errors="coerce").dropna()
    n = len(sub)
    r_mat = _pd.DataFrame(index=cols, columns=cols, dtype=float)
    p_mat = _pd.DataFrame(index=cols, columns=cols, dtype=float)
    for a in cols:
        for b in cols:
            if method == "spearman":
                r, p = _stats.spearmanr(sub[a], sub[b])
            else:
                r, p = _stats.pearsonr(sub[a], sub[b])
            r_mat.loc[a, b] = float(r)
            p_mat.loc[a, b] = float(p)
    return {"method": method, "n": int(n), "r": r_mat, "p_value": p_mat}


def ols(df, y, features):
    """Ordinary least squares: coefficients, SE, t, p, CI, R^2, adjusted R^2."""
    _require("pandas")
    _require("numpy")
    _require("scipy")
    features = list(features)
    missing = [c for c in [y] + features if c not in df.columns]
    if missing:
        raise ValueError(f"column(s) not found: {missing}; available: {list(df.columns)}")
    non_numeric = [c for c in [y] + features
                   if not _pd.api.types.is_numeric_dtype(df[c])]
    if non_numeric:
        raise ValueError(
            "OLS requires numeric columns; encode categorical features first "
            f"(e.g. pandas.get_dummies) — offending columns: {non_numeric}")
    sub = df[[y] + features].apply(_pd.to_numeric, errors="coerce").dropna()
    if len(sub) <= len(features) + 1:
        raise ValueError(
            f"OLS needs n > k+1 after dropping missing values (n={len(sub)}, k={len(features)})")
    Y = sub[y].to_numpy(dtype=float)
    X = sub[features].to_numpy(dtype=float)
    n, p = X.shape
    Xd = _np.column_stack([_np.ones(n), X])
    beta, *_ = _np.linalg.lstsq(Xd, Y, rcond=None)
    fitted = Xd @ beta
    resid = Y - fitted
    dof = n - Xd.shape[1]
    ss_res = float(_np.sum(resid ** 2))
    ss_tot = float(_np.sum((Y - _np.mean(Y)) ** 2))
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else None
    adj_r2 = 1 - (1 - r2) * (n - 1) / dof if (r2 is not None and dof > 0) else None
    sigma2 = ss_res / dof if dof > 0 else _np.nan
    rank = int(_np.linalg.matrix_rank(Xd))
    rank_deficient = rank < Xd.shape[1]
    xtx_inv = _np.linalg.pinv(Xd.T @ Xd)
    cov = sigma2 * xtx_inv
    se = _np.sqrt(_np.maximum(_np.diag(cov), 0.0))
    with _np.errstate(divide="ignore", invalid="ignore"):
        t = _np.where(se > 0, beta / se, _np.nan)
    pvals = 2 * (1 - _stats.t.cdf(_np.abs(t), df=dof))
    tcrit = _stats.t.ppf(0.975, df=dof)
    names = ["intercept"] + features
    coefs = []
    for i, nm in enumerate(names):
        coefs.append({
            "term": nm,
            "coefficient": float(beta[i]),
            "se": float(se[i]),
            "t": float(t[i]),
            "p_value": float(pvals[i]),
            "ci95_low": float(beta[i] - tcrit * se[i]),
            "ci95_high": float(beta[i] + tcrit * se[i]),
        })
    return {"y": y, "features": features, "n": n, "r_squared": r2,
            "adjusted_r_squared": adj_r2, "residual_se": float(_np.sqrt(sigma2)),
            "rank": rank, "rank_deficient": bool(rank_deficient),
            "coefficients": coefs}


# ---------------------------------------------------------------------------
# Plotting
# ---------------------------------------------------------------------------

def _save_fig(fig, out):
    _require("matplotlib")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.savefig(out, dpi=120, bbox_inches="tight")
    _plt.close(fig)
    return out


def plot_group_comparison(df, group, value, out):
    _require("pandas")
    _require("matplotlib")
    g, v = _drop_na_pair(df, group, value)
    fig, ax = _plt.subplots(figsize=(7, 4.5))
    names = sorted(g.astype(str).unique())
    g_str = g.astype(str)
    data = [v[g_str == n] for n in names]
    bp = ax.boxplot(data, showmeans=True, patch_artist=True)
    ax.set_xticks(range(1, len(names) + 1), [f"{n}\n(n={len(d)})" for n, d in zip(names, data)])
    for patch in bp["boxes"]:
        patch.set_facecolor("#cfe3f5")
    # jittered points (fixed seed => reproducible figure)
    for i, d in enumerate(data):
        jx = _np.random.RandomState(0).normal(i + 1, 0.04, size=len(d))
        ax.scatter(jx, d, s=10, alpha=0.4, color="black", linewidths=0)
    ax.set_xlabel(str(group))
    ax.set_ylabel(str(value))
    ax.set_title(f"{value} by {group} (total n={len(v)})")
    return _save_fig(fig, out)


def plot_distribution(df, column, out, bins="auto"):
    _require("pandas")
    _require("matplotlib")
    x = _pd.to_numeric(df[column], errors="coerce").dropna()
    fig, ax = _plt.subplots(figsize=(7, 4))
    ax.hist(x, bins=bins, color="#9ecae1", edgecolor="white")
    ax.set_xlabel(str(column))
    ax.set_ylabel("count")
    ax.set_title(f"Distribution of {column} (n={len(x)})")
    return _save_fig(fig, out)


def plot_scatter(df, x, y, out, color_by=None):
    _require("pandas")
    _require("matplotlib")
    sub_all = df[[x, y] + ([color_by] if color_by else [])].dropna()
    fig, ax = _plt.subplots(figsize=(7, 5))
    if color_by is not None:
        for name, sub in sub_all.groupby(color_by):
            ax.scatter(sub[x], sub[y], s=14, alpha=0.6, label=f"{name} (n={len(sub)})")
        ax.legend(title=str(color_by))
    else:
        ax.scatter(sub_all[x], sub_all[y], s=14, alpha=0.6)
    ax.set_xlabel(str(x))
    ax.set_ylabel(str(y))
    ax.set_title(f"{y} vs {x} (n={len(sub_all)})")
    return _save_fig(fig, out)


def plot_correlation_heatmap(df, columns=None, out=None, method="pearson"):
    _require("pandas")
    _require("matplotlib")
    _require("numpy")
    corr = correlation(df, columns=columns, method=method)
    r = corr["r"].to_numpy(dtype=float)
    cols = list(corr["r"].columns)
    fig, ax = _plt.subplots(figsize=(max(5, len(cols) * 0.9), max(4, len(cols) * 0.7)))
    im = ax.imshow(r, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(cols)), [str(c) for c in cols], rotation=45, ha="right")
    ax.set_yticks(range(len(cols)), [str(c) for c in cols])
    for i in range(len(cols)):
        for j in range(len(cols)):
            ax.text(j, i, f"{r[i, j]:.2f}", ha="center", va="center",
                    fontsize=8, color="black")
    fig.colorbar(im, ax=ax)
    ax.set_title(f"{method} correlation (n={corr['n']})")
    return _save_fig(fig, out) if out else fig


def plot_bar_error(df, group, value, out, error="ci95"):
    _require("pandas")
    _require("matplotlib")
    _require("numpy")
    desc = describe_groups(df, group, value)
    names = list(desc.keys())
    means = [desc[n]["mean"] for n in names]
    if error == "sd":
        err = [desc[n]["sd"] for n in names]
    elif error == "se":
        err = [desc[n]["sd"] / _np.sqrt(desc[n]["n"]) if desc[n]["sd"] else None for n in names]
    else:  # ci95
        err = [(desc[n]["ci95_high"] - desc[n]["mean"]) if desc[n]["ci95_high"] is not None else None for n in names]
    err = [0.0 if e is None else float(e) for e in err]
    fig, ax = _plt.subplots(figsize=(7, 4.5))
    x = _np.arange(len(names))
    ax.bar(x, means, yerr=err, capsize=4, color="#9ecae1", edgecolor="black")
    ax.set_xticks(x, [f"{n}\n(n={desc[n]['n']})" for n in names])
    ax.set_xlabel(str(group))
    ax.set_ylabel(str(value))
    ax.set_title(f"Mean {value} by {group} (± {error})")
    return _save_fig(fig, out)


# ---------------------------------------------------------------------------
# Report and result.json
# ---------------------------------------------------------------------------

def render_report(template_path, context, out_path):
    """Fill a markdown template whose placeholders look like {{ key }}.

    Raises ValueError if a placeholder has no matching key in `context` — a
    missing replacement would otherwise silently erase a number from the
    report (SKILL hard rule: report numbers must come from computed values).
    """
    with open(template_path, "r", encoding="utf-8") as f:
        text = f.read()
    keys = re.findall(r"\{\{\s*([\w.]+)\s*\}\}", text)
    missing = sorted({k for k in keys if k not in context})
    if missing:
        raise ValueError(f"report template placeholders missing from context: {missing}")

    def repl(m):
        key = m.group(1)
        return str(context[key])

    rendered = re.sub(r"\{\{\s*([\w.]+)\s*\}\}", repl, text)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(rendered)
    return out_path


def _to_jsonable(o):
    """Recursively convert numpy/pandas objects to strict-JSON-safe Python."""
    import math
    if _np is not None:
        if isinstance(o, _np.generic):
            o = o.item()
        elif isinstance(o, _np.ndarray):
            return [_to_jsonable(x) for x in o.tolist()]
    if _pd is not None:
        if isinstance(o, _pd.DataFrame):
            return _to_jsonable(o.to_dict())
        if isinstance(o, _pd.Series):
            return _to_jsonable(o.to_dict())
        if isinstance(o, _pd.Timestamp):
            return o.isoformat()
    if isinstance(o, dict):
        return {str(k): _to_jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_to_jsonable(x) for x in o]
    if isinstance(o, (set, frozenset)):
        return [_to_jsonable(x) for x in sorted(o, key=str)]
    if isinstance(o, float):
        if math.isnan(o) or math.isinf(o):
            return None
        return o
    if isinstance(o, (str, int, bool)) or o is None:
        return o
    return str(o)


def write_result_json(path, *, case_id, status, main_results, evidence=None,
                      quality_checks=None, uncertainty=None, changes=None, notes=None,
                      **output_contract_fields):
    """Write result.json: case_id + status + fixed blocks + any output_contract fields.

    All numpy/pandas values are converted to plain JSON; NaN/Inf become null so
    the file is strict JSON.
    """
    payload = {
        "case_id": case_id,
        "status": status,
        "main_results": main_results,
        "evidence": evidence or {},
        "quality_checks": quality_checks or {},
        "uncertainty": uncertainty or {},
        "changes": changes or [],
        "notes": notes or {},
    }
    payload.update(output_contract_fields)
    clean = _to_jsonable(payload)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(clean, f, ensure_ascii=False, indent=2, allow_nan=False)
    return clean


def load_case(path):
    """Read a case.json and normalize the fields the pipeline needs.

    Returns dict with: path, raw, case_id, task (text if present),
    output_contract (raw), required_fields (list from output_contract).
    """
    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"case.json must be an object, got {type(data).__name__}")
    case_id = (data.get("case_id") or data.get("id") or data.get("caseId")
               or os.path.splitext(os.path.basename(path))[0])
    task = data.get("task") or data.get("task_md") or data.get("description") or data.get("prompt")
    oc = data.get("output_contract") or data.get("outputContract") or data.get("output") or {}
    return {"path": path, "raw": data, "case_id": case_id, "task": task,
            "output_contract": oc, "required_fields": output_contract_fields(data),
            "_loaded_case": True}


def output_contract_fields(case):
    """Extract required result field names from a case dict (loaded or raw).

    Accepts output_contract as a dict (field names are its keys) or as a list
    of strings / dicts carrying name/field/key. Returns [] when absent.
    """
    if isinstance(case, str):
        case = load_case(case)
    if isinstance(case, dict) and case.get("_loaded_case"):
        oc = case["output_contract"]
    elif isinstance(case, dict):
        oc = case.get("output_contract") or case.get("outputContract") or case.get("output") or {}
    else:
        return []
    if isinstance(oc, dict):
        return [str(k) for k in oc.keys()]
    if isinstance(oc, list):
        names = []
        for item in oc:
            if isinstance(item, str):
                names.append(item)
            elif isinstance(item, dict):
                nm = item.get("name") or item.get("field") or item.get("key") or item.get("id")
                if nm:
                    names.append(str(nm))
        return names
    return []


def check_result_coverage(result, case, allow_empty=False):
    """Verify every output_contract field is present (and non-empty) in result.

    Returns {"coverage": float 0-1, "missing": [...], "empty": [...],
    "case_id_ok": bool, "status_ok": bool, "complete": bool}.
    """
    required = output_contract_fields(case)
    missing, empty = [], []
    for f in required:
        if f not in result:
            missing.append(f)
        else:
            v = result[f]
            if not allow_empty and (v is None or v == "" or v == [] or v == {}):
                empty.append(f)
    n = len(required)
    coverage = 1.0 if n == 0 else (n - len(missing) - len(empty)) / n
    case_id_ok = "case_id" in result and bool(result.get("case_id"))
    status_ok = result.get("status") in ("success", "partial", "failed")
    return {"coverage": coverage, "missing": missing, "empty": empty,
            "case_id_ok": case_id_ok, "status_ok": status_ok,
            "complete": (not missing and not empty and case_id_ok and status_ok)}


def write_run_log(path, commands, extra=None):
    """Write an execution log with commands, versions, and extra facts."""
    lines = ["# run.log", "", "## dependency versions"]
    for k, v in dependency_versions().items():
        lines.append(f"- {k}: {v}")
    lines += ["", "## commands"]
    lines += [f"- {c}" for c in commands]
    if extra:
        lines += ["", "## extra"]
        for k, v in extra.items():
            lines.append(f"- {k}: {v}")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def selftest(verbose=True):
    """Self-check on synthetic data: exercises every primitive without input files.

    Run `python scripts/datasteps.py --selftest` in the runtime before starting a
    real case, to confirm the scientific stack works and the primitives behave.
    Returns a dict of check name -> bool; raises on fatal failure.
    """
    import shutil
    import uuid
    _require("pandas"); _require("numpy"); _require("scipy"); _require("matplotlib")
    checks = {}
    # Create the scratch dir under the current working directory (the agent's
    # /app/work): some restricted runtimes deny writes to the system TEMP dir,
    # and mkdtemp's 0o700 mode can be denied on Windows sandboxes.
    td = os.path.join(os.getcwd(), f"datasteps_selftest_{uuid.uuid4().hex[:8]}")
    os.makedirs(td, exist_ok=True)
    try:
        # 1) header CSV round-trip + type-confusion detection
        csv = os.path.join(td, "h.csv")
        with open(csv, "w", encoding="utf-8") as f:
            f.write("grp,num,code\nA,1.0,10\nA,2.0,11\nB,5.0,12\nB,6.0,13\n")
        df, meta = read_table(csv)
        checks["read_csv_header"] = (list(df.columns) == ["grp", "num", "code"]) and meta["delimiter"] == ","
        # 2) headerless CSV
        csv2 = os.path.join(td, "nh.csv")
        with open(csv2, "w", encoding="utf-8") as f:
            f.write("A,1.0\nA,2.0\nB,5.0\nB,6.0\n")
        df2, _ = read_table(csv2)
        checks["read_csv_no_header"] = df2.shape == (4, 2)
        # 3) cleaning ledger records removed indices
        led = CleanLedger(df.copy())
        led.drop_duplicates(subset=["grp"], keep="first", reason="selftest dedup")
        checks["ledger_removed_indices"] = (len(led.df) == 2 and
                                            led.log[-1].get("n_removed_indices") == 2)
        # 4) group comparison + posthoc + effect size
        g = _pd.DataFrame({"g": ["a"] * 8 + ["b"] * 8 + ["c"] * 8,
                           "v": [1, 2, 3, 4, 1, 2, 3, 4,
                                 10, 11, 12, 13, 10, 11, 12, 13,
                                 30, 31, 32, 33, 30, 31, 32, 33]})
        res = compare_groups(g, "g", "v")
        checks["compare_groups"] = (res["p_value"] < 0.05 and
                                    "effect_size" in res and
                                    len(res.get("posthoc", [])) == 3)
        # 5) correlation + OLS
        corr = correlation(g.assign(v2=[x * 2 for x in g["v"]]), ["v", "v2"])
        checks["correlation"] = abs(float(corr["r"].loc["v", "v2"]) - 1.0) < 1e-9
        o = ols(_pd.DataFrame({"y": [2, 4, 6, 8, 10], "x": [1, 2, 3, 4, 5]}), "y", ["x"])
        checks["ols"] = abs(o["r_squared"] - 1.0) < 1e-9 and abs(o["coefficients"][1]["coefficient"] - 2.0) < 1e-9
        # 6) strict JSON + numpy scalar conversion
        p = os.path.join(td, "result.json")
        write_result_json(p, case_id="selftest", status="success",
                          main_results=corr, evidence={}, quality_checks={},
                          uncertainty={}, changes=[], notes={})
        loaded = json.load(open(p, encoding="utf-8"))
        checks["result_json_strict"] = (loaded["main_results"]["r"]["v"]["v2"] == 1.0)
        # 7) plots
        png = os.path.join(td, "x.png")
        plot_group_comparison(g, "g", "v", png)
        checks["plot"] = os.path.exists(png) and os.path.getsize(png) > 1000
        # 8) render_report strictness
        tpl = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "templates", "report.md")
        checks["template_present"] = os.path.exists(tpl)
        if os.path.exists(tpl):
            ctx = {k: "x" for k in re.findall(r"\{\{\s*([\w.]+)\s*\}\}", open(tpl, encoding="utf-8").read())}
            out = os.path.join(td, "r.md")
            render_report(tpl, ctx, out)
            checks["render_report"] = "{{" not in open(out, encoding="utf-8").read()
        # 9) output contract coverage
        case = {"output_contract": {"mean": "x", "p": "x"}}
        checks["coverage_missing"] = check_result_coverage({"case_id": "c", "status": "partial", "mean": 1}, case)["missing"] == ["p"]
    finally:
        shutil.rmtree(td, ignore_errors=True)
    ok = all(checks.values())
    if verbose:
        for k, v in checks.items():
            print(f"[{'PASS' if v else 'FAIL'}] {k}")
        print("selftest:", "PASS" if ok else "FAIL", "|", dependency_versions())
    if not ok:
        raise RuntimeError(f"selftest failed: {[k for k, v in checks.items() if not v]}")
    return checks


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        print("usage: python datasteps.py --selftest")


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

import csv
import hashlib
import io
import json
import math
import os
import re
import sqlite3
import sys
import urllib.parse
from dataclasses import dataclass, field

__version__ = "1.4.0"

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

# Order matters: multi-byte encodings first, single-byte fallbacks last so that
# cp1252/gbk files are detected before latin-1 decodes everything.
_ENCODINGS = ("utf-8-sig", "utf-8", "gbk", "cp1252", "latin-1")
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
    """Pick the delimiter that yields a consistent column count over sample lines.

    Uses csv.reader so commas inside quoted fields do not distort the count.
    """
    lines = [ln for ln in text.splitlines()[:20] if ln.strip()]
    if not lines:
        return ","
    sample = "\n".join(lines)
    best, best_score = ",", -1
    for d in _DELIMS:
        try:
            counts = [len(row) for row in csv.reader(io.StringIO(sample), delimiter=d)]
        except Exception:
            continue
        if not counts:
            continue
        most = max(set(counts), key=counts.count)
        score = counts.count(most) - (0.5 if most <= 1 else 0.0)
        if score > best_score:
            best, best_score = d, score
    return best


def _sniff_header(path: str, delimiter: str, encoding: str):
    """Return True if the first line looks like a header row."""
    with open(path, "r", encoding=encoding, errors="replace") as f:
        first = f.readline().rstrip("\n")
        second = f.readline().rstrip("\n")
    try:
        c1 = [c.strip() for c in next(csv.reader([first], delimiter=delimiter))]
        c2 = [c.strip() for c in next(csv.reader([second], delimiter=delimiter))]
    except Exception:
        c1 = [c.strip() for c in first.split(delimiter)]
        c2 = [c.strip() for c in second.split(delimiter)]
    first_all_nonnum = bool(c1) and all(not _is_numberlike(c) for c in c1 if c)
    second_has_num = any(_is_numberlike(c) for c in c2 if c)
    return first_all_nonnum and second_has_num


def _read_csv_like(path: str, delimiter: str, encoding: str, **read_kwargs):
    _require("pandas")
    has_header = _sniff_header(path, delimiter, encoding)
    kwargs = dict(sep=delimiter, encoding=encoding, header=0 if has_header else None)
    kwargs.update(read_kwargs)
    try:
        df = _pd.read_csv(path, **kwargs)
    except Exception as e:
        # Common cause: malformed rows / mixed column counts. Retry leniently and
        # report clearly instead of dying with an opaque ParserError.
        if type(e).__name__ == "ParserError" and "on_bad_lines" not in kwargs:
            try:
                df = _pd.read_csv(path, sep=delimiter, encoding=encoding,
                                  header=0 if has_header else None,
                                  on_bad_lines="skip")
            except Exception:
                raise RuntimeError(
                    f"CSV parse failed for {path}: {e}. Check delimiter={delimiter!r}, "
                    f"encoding={encoding!r}, or pass on_bad_lines='skip'/fix malformed rows."
                ) from e
        else:
            raise RuntimeError(
                f"CSV parse failed for {path}: {e}. Check delimiter={delimiter!r}, "
                f"encoding={encoding!r}, or fix malformed rows."
            ) from e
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


def sqlite_query(path, sql, params=None):
    """Run a read-only SQL query against a SQLite database → (DataFrame, meta).

    Only SELECT / WITH / PRAGMA (read-only, no '=' assignment) / EXPLAIN
    statements are accepted; writes raise ValueError (use sqlite3 directly for
    schema changes). meta records the SQL text, row count and column names.
    """
    _require("pandas")
    if not os.path.exists(path):
        raise FileNotFoundError(f"database not found: {path}")
    s = str(sql)
    if not re.match(r"^\s*(select|with|pragma|explain)\b", s, flags=re.I):
        raise ValueError("sqlite_query only allows read-only SELECT/WITH/PRAGMA/EXPLAIN statements")
    if re.match(r"^\s*pragma\b", s, flags=re.I) and "=" in s:
        raise ValueError("sqlite_query rejects PRAGMA assignments (containing '='); use read-only PRAGMA only")
    con = None
    try:
        try:
            # URL-encode the absolute path so spaces, '?' and '#' are safe in the URI
            uri_path = urllib.parse.quote(os.path.abspath(path).replace("\\", "/"), safe="/:")
            con = sqlite3.connect(f"file:{uri_path}?mode=ro", uri=True)
        except Exception:
            con = sqlite3.connect(path)
        df = _pd.read_sql_query(sql, con, params=params)
    except Exception as e:
        raise RuntimeError(f"SQLite query failed for {path}: {e}; sql={s[:300]}") from e
    finally:
        if con is not None:
            con.close()
    return df, {"sql": s, "n_rows": int(len(df)), "columns": [str(c) for c in df.columns],
                "params": _to_jsonable(params) if params is not None else None}


def read_table(path: str, **read_kwargs):
    """Read a CSV/TSV/Excel/SQLite file into (data, meta).

    Returns
    -------
    data : DataFrame when the source has ONE table/sheet; dict[str, DataFrame]
           when there are several (use first_table(data) to pick the first).
    meta : dict with 'format', 'encoding'/'delimiter' or 'schema', 'shape'/'shape(s)',
           and 'warnings' (non-fatal issues).
    read_kwargs are forwarded to the pandas reader (e.g. on_bad_lines='skip',
    sheet_name=...).
    """
    _require("pandas")
    if not os.path.exists(path):
        raise FileNotFoundError(f"file not found: {path}")
    ext = os.path.splitext(path)[1].lower()
    warnings_ = []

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
                    warnings_.append(f"failed to read sqlite table {t}: {e}")
                    print(f"[datasteps] warn: failed to read sqlite table {t}: {e}", file=sys.stderr)
        finally:
            con.close()
        meta = {"format": "sqlite", "tables": tables, "schema": sch["columns"],
                "shape": {t: d.shape for t, d in out.items()}, "warnings": warnings_}
        if errors:
            meta["errors"] = errors
        if len(out) == 1:
            t = next(iter(out))
            meta["table"] = t
            meta["shape"] = out[t].shape
            return out[t], meta
        return out, meta

    if ext in (".xlsx", ".xls"):
        sheet_name = read_kwargs.pop("sheet_name", None)
        try:
            sheets = _pd.read_excel(path, sheet_name=sheet_name if sheet_name is not None else None)
        except ImportError as e:
            hint = "xlrd>=2.0.1" if ext == ".xls" else "openpyxl"
            raise RuntimeError(
                f"Cannot read {ext} file: {e}. Install the missing Excel engine "
                f"({hint}), or convert the file to CSV and re-read."
            ) from e
        if isinstance(sheets, _pd.DataFrame):  # explicit sheet_name given
            return sheets, {"format": ext, "sheets": [sheet_name],
                            "shape": sheets.shape, "warnings": warnings_}
        meta = {"format": ext, "sheets": list(sheets.keys()),
                "shape": {s: d.shape for s, d in sheets.items()}, "warnings": warnings_}
        if len(sheets) == 1:
            s = next(iter(sheets))
            meta["sheet"] = s
            meta["shape"] = sheets[s].shape
            return sheets[s], meta
        return sheets, meta

    if ext in (".json", ".jsonl"):
        try:
            with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
                if ext == ".jsonl":
                    rows = [json.loads(ln) for ln in f if ln.strip()]
                    df = _pd.json_normalize(rows) if rows and isinstance(rows[0], dict) else _pd.DataFrame(rows)
                    return df, {"format": "jsonl", "shape": df.shape, "warnings": warnings_}
                data = json.load(f)
        except Exception as e:
            raise RuntimeError(f"JSON parse failed for {path}: {e}") from e

        def _records_df(rows):
            return _pd.json_normalize(rows) if rows and isinstance(rows[0], dict) else _pd.DataFrame(rows)

        def _collect(obj, prefix=""):
            tables = {}
            if isinstance(obj, list):
                if obj:
                    tables[prefix or "table"] = _records_df(obj)
                return tables
            if isinstance(obj, dict):
                if obj and all(not isinstance(v, (dict, list)) for v in obj.values()):
                    return {prefix or "table": _pd.DataFrame([obj])}
                vals = list(obj.values())
                if obj and all(isinstance(v, list) for v in vals) and not any(
                        any(isinstance(x, dict) for x in v) for v in vals):
                    try:
                        return {prefix or "table": _pd.DataFrame(obj)}
                    except Exception:
                        pass
                for k, v in obj.items():
                    sub = _collect(v, f"{prefix}.{k}" if prefix else str(k))
                    tables.update(sub)
            return tables

        tables = _collect(data)
        if tables:
            meta = {"format": "json", "tables": list(tables.keys()),
                    "shape": {k: d.shape for k, d in tables.items()}, "warnings": warnings_}
            if len(tables) == 1:
                k = next(iter(tables))
                meta["table"] = k
                meta["shape"] = tables[k].shape
                return tables[k], meta
            return tables, meta
        raise ValueError(
            f"Unsupported JSON table structure in {path}: expected records/record lists/dict of lists")

    if ext in (".parquet", ".feather", ".ods", ".sav", ".dta"):
        hints = {".parquet": "pyarrow", ".feather": "pyarrow", ".ods": "odfpy",
                 ".sav": "pyreadstat", ".dta": "pandas built-in"}
        try:
            if ext == ".parquet":
                df = _pd.read_parquet(path, **read_kwargs)
            elif ext == ".feather":
                df = _pd.read_feather(path, **read_kwargs)
            elif ext == ".ods":
                df = _pd.read_excel(path, engine="odf", **read_kwargs)
            elif ext == ".sav":
                df = _pd.read_spss(path, **read_kwargs)
            else:
                df = _pd.read_stata(path, **read_kwargs)
        except Exception as e:
            raise RuntimeError(
                f"Cannot read {ext} file: {e}. Install optional engine ({hints.get(ext, '?')}) "
                "or convert the file to CSV and re-read.") from e
        return df, {"format": ext, "shape": df.shape, "warnings": warnings_}

    # plain text
    encoding = detect_encoding(path)
    with open(path, "r", encoding=encoding, errors="replace") as f:
        text = f.read()
    delim = detect_delimiter(text)
    df = _read_csv_like(path, delim, encoding, **read_kwargs)
    return df, {"format": ext or "text", "encoding": encoding, "delimiter": delim,
                "shape": df.shape, "warnings": warnings_}


def first_table(data):
    """Return the first non-empty DataFrame from read_table output (DataFrame or dict)."""
    if data is None:
        raise ValueError("no table available (data is None)")
    if not isinstance(data, dict):
        return data
    if not data:
        raise ValueError("no tables found in the source")
    for name, df in data.items():
        try:
            if df is not None and len(df) > 0:
                return df
        except Exception:
            continue
    return next(iter(data.values()))


def discover_inputs(input_dir, hash_files=True, max_hash_bytes=50 * 1024 * 1024):
    """List input files with format, size, SHA256 (for <=50MB) and a short preview.

    Gives Phase 0 a deterministic inventory of /input without reading whole files.
    """
    if not os.path.isdir(input_dir):
        raise NotADirectoryError(f"input dir not found: {input_dir}")
    out = []
    for root, dirs, names in os.walk(input_dir):
        dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", ".git"))
        for n in sorted(names):
            p = os.path.join(root, n)
            rel = os.path.relpath(p, input_dir).replace("\\", "/")
            size = os.path.getsize(p)
            info = {"path": rel, "abs_path": p, "size_bytes": size,
                    "ext": os.path.splitext(n)[1].lower()}
            if hash_files and size <= max_hash_bytes:
                h = hashlib.sha256()
                with open(p, "rb") as f:
                    for chunk in iter(lambda: f.read(1 << 20), b""):
                        h.update(chunk)
                info["sha256"] = h.hexdigest()
            if info["ext"] in (".csv", ".tsv", ".txt", ".md", ".json"):
                try:
                    with open(p, "r", encoding=detect_encoding(p), errors="replace") as f:
                        info["preview"] = [ln.rstrip("\n") for ln in f.readlines()[:5]]
                except Exception:
                    pass
            out.append(info)
    return out


def profile_tables(data):
    """Inventory one DataFrame or every table in a dict of DataFrames."""
    if isinstance(data, dict):
        return {name: inventory(df) for name, df in data.items() if df is not None}
    return inventory(data)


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
            "pct_duplicate_rows": round(100.0 * n_dup / max(len(df), 1), 2),
            "n_missing_total": int(df.isna().sum().sum()),
            "missing_columns": [str(c) for c in df.columns if int(df[c].isna().sum()) > 0]}


def detect_sentinels(df, candidates=(-999, -99, 999, 0)):
    """Report exact sentinel-like values (e.g. -999, -99, 0) per numeric column.

    These are common stand-ins for missing data that pandas will NOT treat as NA.
    Returns {column: {value: count}} for candidates that actually occur; the agent
    decides whether to treat them as missing (record the rule in CleanLedger).
    """
    _require("pandas")
    out = {}
    for c in df.columns:
        s = df[c]
        if not _pd.api.types.is_numeric_dtype(s):
            continue
        hits = {}
        for v in candidates:
            n = int((s == v).sum())
            if n > 0:
                hits[str(v)] = n
        if hits:
            out[str(c)] = hits
    return out


def check_schema(df, expected, units=None, actual_units=None):
    """Compare a DataFrame against an expected schema / data dictionary.

    expected: list of required column names, or dict {col: spec}; spec may be a
    kind string ('numeric' | 'categorical' | 'datetime' | 'text' | 'bool') or a
    dict with keys: kind/type, unit, min, max, allowed_values, unique,
    allow_numeric (for categorical columns holding integer codes).
    units: optional {col: expected unit}; actual_units: optional {col: actual unit}
    to compare against expected units.
    Returns missing, extra, type_mismatches, violations, unit_mismatches, ok.
    """
    _require("pandas"); _require("numpy")
    cols = list(df.columns)
    if isinstance(expected, (list, tuple, set)):
        expected = {c: {} for c in expected}
    required = list(expected.keys())
    missing = [c for c in required if c not in cols]
    extra = [c for c in cols if c not in expected]
    mismatches, violations, unit_mismatches = [], [], []
    for c in required:
        if c not in cols:
            continue
        spec = expected[c]
        kind = spec if isinstance(spec, str) else (spec.get("kind") or spec.get("type"))
        if kind:
            s = df[c]
            ok = True
            k = str(kind).lower()
            if k in ("numeric", "float", "int", "number"):
                ok = bool(_pd.api.types.is_numeric_dtype(s))
            elif k in ("categorical", "category", "text", "string", "object"):
                if _pd.api.types.is_numeric_dtype(s) and not (isinstance(spec, dict) and spec.get("allow_numeric")):
                    ok = False
                else:
                    ok = not bool(_pd.api.types.is_datetime64_any_dtype(s))
            elif k in ("datetime", "date"):
                ok = bool(_pd.api.types.is_datetime64_any_dtype(s))
            elif k in ("bool", "boolean"):
                ok = bool(_pd.api.types.is_bool_dtype(s))
            if not ok:
                mismatches.append({"column": c, "expected": kind, "actual": str(s.dtype)})
        if isinstance(spec, dict):
            s = df[c]
            if spec.get("unique") and bool(s.dropna().duplicated().any()):
                violations.append({"column": c, "rule": "unique", "detail": "duplicate non-missing values"})
            if "allowed_values" in spec and spec["allowed_values"] is not None:
                allowed = set(spec["allowed_values"])
                bad = sorted({str(x) for x in s.dropna().unique() if x not in allowed})
                if bad:
                    violations.append({"column": c, "rule": "allowed_values",
                                       "detail": f"unexpected values: {bad[:10]}"})
            if "min" in spec or "max" in spec:
                nums = _pd.to_numeric(s, errors="coerce").dropna()
                if len(nums):
                    if "min" in spec and float(nums.min()) < float(spec["min"]):
                        violations.append({"column": c, "rule": "min", "detail": f"min={float(nums.min())} < {spec['min']}"})
                    if "max" in spec and float(nums.max()) > float(spec["max"]):
                        violations.append({"column": c, "rule": "max", "detail": f"max={float(nums.max())} > {spec['max']}"})
        exp_unit = None
        if isinstance(spec, dict):
            exp_unit = spec.get("unit")
        if exp_unit is None and isinstance(units, dict):
            exp_unit = units.get(c)
        if exp_unit is not None:
            # unit metadata cannot be inferred from a bare DataFrame; compare only
            # when the caller supplies actual_units alongside the expected dictionary
            actual_unit = actual_units.get(c) if isinstance(actual_units, dict) else None
            if actual_unit is not None and str(actual_unit).strip().lower() != str(exp_unit).strip().lower():
                unit_mismatches.append({"column": c, "expected": str(exp_unit), "actual": str(actual_unit)})
    return {"missing": missing, "extra": extra, "type_mismatches": mismatches,
            "violations": violations, "unit_mismatches": unit_mismatches,
            "unit_note": "DataFrame carries no unit metadata; pass actual units to compare values",
            "ok": not missing and not mismatches and not violations and not unit_mismatches}


def duplicate_report(df, subset=None):
    """Audit duplicate records/keys: counts, conflicting columns, example groups."""
    _require("pandas")
    subset = list(subset) if subset else list(df.columns)
    missing = [c for c in subset if c not in df.columns]
    if missing:
        raise ValueError(f"duplicate_report key column(s) not found: {missing}")
    dup_mask = df.duplicated(subset=subset, keep=False)
    n_extra = int(df.duplicated(subset=subset, keep="first").sum())
    groups = df[dup_mask].groupby(subset, dropna=False, sort=False)
    conflicts = {}
    examples = []
    for key, g in groups:
        conf = [str(c) for c in df.columns if c not in subset and g[c].nunique(dropna=False) > 1]
        for c in conf:
            conflicts[c] = conflicts.get(c, 0) + 1
        if len(examples) < 5:
            examples.append({"key": [str(x) for x in (key if isinstance(key, tuple) else (key,))],
                             "n_rows": int(len(g)), "conflicting_columns": conf})
    return {"subset": [str(c) for c in subset], "n_duplicate_groups": int(groups.ngroups),
            "n_rows_in_duplicate_groups": int(dup_mask.sum()),
            "n_extra_rows_if_keep_first": n_extra,
            "conflicting_columns": conflicts, "example_groups": examples}


def missing_report(df, by=None):
    """Missingness audit: per-column counts, complete rows, top patterns, optional by-group rates."""
    _require("pandas"); _require("numpy")
    n = len(df)
    per_col = {str(c): {"n_missing": int(df[c].isna().sum()),
                        "pct_missing": round(100.0 * float(df[c].isna().mean()), 2)}
               for c in df.columns}
    mask = df.isna()
    rows_any = int(mask.any(axis=1).sum())
    complete_rows = int((~mask.any(axis=1)).sum())
    patterns = []
    try:
        pat = mask.apply(lambda r: tuple(c for c in df.columns if r[c]), axis=1)
        vc = pat.value_counts().head(5)
        for k, v in vc.items():
            patterns.append({"missing_columns": [str(x) for x in k], "n_rows": int(v)})
    except Exception:
        pass
    out = {"n_rows": int(n), "n_columns": int(df.shape[1]),
           "n_cells_missing": int(mask.sum().sum()),
           "n_rows_any_missing": rows_any, "n_complete_rows": complete_rows,
           "per_column": per_col, "top_patterns": patterns}
    if by is not None:
        if by not in df.columns:
            raise ValueError(f"missing_report group column {by!r} not found")
        grp_rates = {}
        for name, g in df.groupby(by, dropna=False):
            grp_rates[str(name)] = {"n": int(len(g)),
                                    "pct_missing": {str(c): round(100.0 * float(g[c].isna().mean()), 2)
                                                    for c in df.columns}}
        out["by"] = str(by)
        out["by_group"] = grp_rates
    return out


def outlier_report(df, columns=None, method="iqr", k=1.5):
    """Count outliers per numeric column with detect_outliers (no rows removed)."""
    _require("pandas")
    if columns is None:
        columns = [c for c in df.columns if _pd.api.types.is_numeric_dtype(df[c])]
    out = {}
    for c in columns:
        mask = detect_outliers(df[c], method=method, k=k)
        n = int(mask.sum())
        out[str(c)] = {"n_outliers": n,
                       "pct_outliers": round(100.0 * n / max(len(df), 1), 2),
                       "method": method, "k": k}
    return out


def coerce_datetime(df, columns, errors="coerce"):
    """Parse datetime columns and report invalid (non-missing) entries turned into NaT."""
    _require("pandas")
    cols = [columns] if isinstance(columns, str) else list(columns)
    out = df.copy()
    report = {}
    for c in cols:
        if c not in out.columns:
            raise ValueError(f"column {c!r} not found; available: {list(out.columns)}")
        raw = out[c]
        parsed = _pd.to_datetime(raw, errors=errors)
        invalid = int((parsed.isna() & raw.notna()).sum())
        out[c] = parsed
        report[str(c)] = {"n_invalid": invalid, "dtype": str(parsed.dtype)}
    return out, report


def encode_categorical(df, columns=None, drop_first=False, max_levels=30):
    """One-hot encode categorical columns for modeling; returns (encoded_df, mapping)."""
    _require("pandas"); _require("numpy")
    if columns is None:
        columns = [c for c in df.columns
                   if not _pd.api.types.is_numeric_dtype(df[c])
                   and not _pd.api.types.is_datetime64_any_dtype(df[c])
                   and not _pd.api.types.is_bool_dtype(df[c])]
    columns = [columns] if isinstance(columns, str) else list(columns)
    pieces = [df]
    levels = {}
    for c in columns:
        if c not in df.columns:
            raise ValueError(f"column {c!r} not found; available: {list(df.columns)}")
        vals = df[c].astype("string")
        vc = vals.value_counts(dropna=False)
        if len(vc) > max_levels:
            raise ValueError(f"column {c!r} has {len(vc)} levels > max_levels={max_levels}; "
                             "reduce cardinality or set max_levels explicitly")
        dummies = _pd.get_dummies(vals, prefix=str(c), prefix_sep="=",
                                  drop_first=drop_first, dtype=float)
        pieces.append(dummies)
        levels[str(c)] = [str(x) for x in vc.index.tolist()]
    return _pd.concat(pieces, axis=1), {"encoded_columns": [str(c) for c in columns],
                                        "levels": levels, "drop_first": bool(drop_first)}


_UNIT_FACTORS = {
    "length": {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0, "in": 0.0254, "ft": 0.3048},
    "mass": {"mg": 1e-3, "g": 1.0, "kg": 1000.0, "lb": 453.59237},
    "volume": {"ml": 1.0, "l": 1000.0, "dl": 100.0},
    "time": {"s": 1.0, "sec": 1.0, "min": 60.0, "h": 3600.0, "hr": 3600.0, "day": 86400.0},
}


def _unit_dim(u):
    key = str(u).strip().lower()
    for dim, table in _UNIT_FACTORS.items():
        if key in table:
            return dim, table[key]
    return None, None


def convert_units(df, column, from_unit, to_unit, new_column=None):
    """Convert a numeric column between compatible units (length/mass/volume/time/temperature).

    Returns (new_df, meta) without modifying the input DataFrame. Temperature
    supports C/F/K; other units use base-factor ratios.
    """
    _require("pandas"); _require("numpy")
    if column not in df.columns:
        raise ValueError(f"column {column!r} not found; available: {list(df.columns)}")
    fu, tu = str(from_unit).strip().lower(), str(to_unit).strip().lower()
    x = _pd.to_numeric(df[column], errors="coerce")
    target = new_column or column
    out = df.copy()
    temp = {"c", "f", "k"}
    if fu in temp and tu in temp:
        # to Celsius, then to target
        if fu == "c":
            c = x
        elif fu == "f":
            c = (x - 32.0) * 5.0 / 9.0
        else:
            c = x - 273.15
        if tu == "c":
            y = c
        elif tu == "f":
            y = c * 9.0 / 5.0 + 32.0
        else:
            y = c + 273.15
        out[target] = y
        return out, {"column": str(column), "new_column": str(target), "from": fu, "to": tu,
                     "kind": "temperature", "affine": True}
    d1, f1 = _unit_dim(fu)
    d2, f2 = _unit_dim(tu)
    if d1 is None or d2 is None or d1 != d2:
        raise ValueError(f"incompatible or unknown units: {from_unit!r} -> {to_unit!r}")
    factor = f1 / f2
    out[target] = x * factor
    return out, {"column": str(column), "new_column": str(target), "from": fu, "to": tu,
                 "kind": d1, "factor": float(factor)}


def check_units(actual, expected):
    """Compare recorded units against expected units ({col: unit}); returns mismatches."""
    mismatches = []
    for col, exp in expected.items():
        act = actual.get(col) if isinstance(actual, dict) else None
        if act is None or str(act).strip().lower() != str(exp).strip().lower():
            mismatches.append({"column": str(col), "expected": str(exp),
                               "actual": None if act is None else str(act)})
    return {"mismatches": mismatches, "ok": not mismatches}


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

    def replace_values(self, column, mapping, reason="replace sentinel values"):
        """Replace specific values (e.g. sentinel -999 -> NaN) and record counts."""
        _require("pandas"); _require("numpy")
        before = len(self.df)
        n_repl = {}
        for k, v in mapping.items():
            n = int((self.df[column] == k).sum())
            if n:
                n_repl[str(k)] = n
        self.df[column] = self.df[column].replace(mapping)
        return self._record("replace_values", reason, before, affected_cols=[column],
                            extra={"mapping": {str(k): str(v) for k, v in mapping.items()},
                                   "n_replaced": n_repl})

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

    def winsorize(self, column, lower=0.01, upper=0.99, reason="winsorize outliers"):
        """Clip extreme values to the [lower, upper] quantiles instead of dropping rows."""
        _require("pandas"); _require("numpy")
        before = len(self.df)
        x = _pd.to_numeric(self.df[column], errors="coerce")
        lo = float(_np.nanquantile(x, lower))
        hi = float(_np.nanquantile(x, upper))
        n_changed = int(((x < lo) | (x > hi)).sum())
        self.df[column] = x.clip(lower=lo, upper=hi)
        return self._record("winsorize", reason, before, affected_cols=[column],
                            extra={"lower_q": lower, "upper_q": upper,
                                   "clip_low": lo, "clip_high": hi,
                                   "n_clipped": n_changed})

    def flag_outliers(self, column, method="iqr", k=1.5, flag_col=None,
                      reason="flag outliers (keep rows)"):
        """Add a boolean column marking outliers without dropping any row."""
        _require("pandas")
        before = len(self.df)
        mask = detect_outliers(self.df[column], method=method, k=k)
        fc = flag_col or f"{column}_outlier"
        self.df[fc] = mask.astype(bool)
        return self._record("flag_outliers", reason, before, affected_cols=[column, fc],
                            extra={"method": method, "k": k,
                                   "n_flagged": int(mask.sum()), "flag_column": fc})

    def filter_rows(self, mask, reason="filter rows", reset_index=False):
        """Keep rows where mask is True. Preserves the original index by default
        so removed_row_indices stay traceable to the source rows."""
        _require("pandas")
        before = len(self.df)
        before_idx = list(self.df.index)
        self.df = self.df[mask]
        if reset_index:
            self.df = self.df.reset_index(drop=True)
        return self._record("filter_rows", reason, before,
                            affected_cols=[], extra={"rows_kept": int(len(self.df)),
                                                     "reset_index": bool(reset_index)},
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


def describe_numeric(df, columns=None, alpha=0.05):
    """Descriptive statistics for numeric columns (n, mean, sd, median, IQR, CI95, missing)."""
    _require("pandas"); _require("numpy"); _require("scipy")
    if columns is None:
        columns = [c for c in df.columns if _pd.api.types.is_numeric_dtype(df[c])]
    columns = list(columns)
    out = {}
    for c in columns:
        if c not in df.columns:
            raise ValueError(f"column {c!r} not found; available: {list(df.columns)}")
        x = _pd.to_numeric(df[c], errors="coerce")
        n_missing = int(x.isna().sum())
        x = x.dropna().to_numpy(dtype=float)
        n = len(x)
        if n == 0:
            out[str(c)] = {"n": 0, "n_missing": n_missing, "mean": None, "sd": None,
                           "median": None, "q1": None, "q3": None, "min": None,
                           "max": None, "ci95_low": None, "ci95_high": None}
            continue
        mean = float(_np.mean(x))
        sd = float(_np.std(x, ddof=1)) if n > 1 else None
        lo = hi = None
        if n > 1 and sd is not None:
            tcrit = float(_stats.t.ppf(1 - alpha / 2, df=n - 1))
            se = sd / _np.sqrt(n)
            lo, hi = mean - tcrit * se, mean + tcrit * se
        out[str(c)] = {
            "n": n, "n_missing": n_missing, "mean": mean, "sd": sd,
            "median": float(_np.median(x)),
            "q1": float(_np.percentile(x, 25)), "q3": float(_np.percentile(x, 75)),
            "min": float(_np.min(x)), "max": float(_np.max(x)),
            "ci95_low": lo, "ci95_high": hi,
        }
    return {"n_rows": int(len(df)), "columns": out}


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
    if method in ("fdr_bh", "bh", "benjamini_hochberg"):
        order = _np.argsort(p)
        ranked = p[order]
        q = ranked * m / _np.arange(1, m + 1)
        q = _np.minimum.accumulate(q[::-1])[::-1]
        q = _np.clip(q, 0.0, 1.0)
        adj = _np.empty(m)
        adj[order] = q
        return adj
    raise ValueError(
        f"unknown correction: {method!r} (use 'bonferroni', 'holm', 'fdr_bh', or 'none')")


def _pairs(names):
    return [(i, j) for i in range(len(names)) for j in range(i + 1, len(names))]


def _cohen_d(xa, xb):
    _require("numpy")
    n1, n2 = len(xa), len(xb)
    if n1 < 2 or n2 < 2:
        return None
    sp = _np.sqrt(((n1 - 1) * _np.var(xa, ddof=1) + (n2 - 1) * _np.var(xb, ddof=1))
                  / (n1 + n2 - 2))
    return float((_np.mean(xa) - _np.mean(xb)) / sp) if sp > 0 else None


def _mean_diff_ci(xa, xb, alpha=0.05):
    """Mean difference (a - b) with Welch 95% CI."""
    _require("numpy"); _require("scipy")
    n1, n2 = len(xa), len(xb)
    diff = float(_np.mean(xa) - _np.mean(xb))
    if n1 < 2 or n2 < 2:
        return diff, None, None
    v1, v2 = float(_np.var(xa, ddof=1)), float(_np.var(xb, ddof=1))
    se = _np.sqrt(v1 / n1 + v2 / n2)
    if se == 0:
        return diff, diff, diff
    df = (v1 / n1 + v2 / n2) ** 2 / (((v1 / n1) ** 2) / (n1 - 1) + ((v2 / n2) ** 2) / (n2 - 1))
    tcrit = _stats.t.ppf(1 - alpha / 2, df=df)
    return diff, diff - tcrit * se, diff + tcrit * se


def _posthoc_parametric(groups, names, correction):
    """Pairwise post-hoc after ANOVA: Tukey HSD when scipy provides it, else
    Student t pairwise with the requested p-value adjustment. Each pair carries
    mean difference, 95% CI and Cohen's d."""
    _require("scipy")
    out = []
    pairs = _pairs(names)
    # Prefer Tukey HSD (controls family-wise error directly)
    if hasattr(_stats, "tukey_hsd"):
        try:
            tk = _stats.tukey_hsd(*[groups[n] for n in names])
            try:
                ci = tk.confidence_interval(confidence_level=0.95)
            except Exception:
                ci = None
            for i, j in pairs:
                p = float(tk.pvalue[i, j])
                diff, lo, hi = _mean_diff_ci(groups[names[i]], groups[names[j]])
                out.append({"pair": [names[i], names[j]],
                            "statistic": float(tk.statistic[i, j]),
                            "mean_diff": diff,
                            "ci95_low": float(ci.low[i, j]) if ci is not None else lo,
                            "ci95_high": float(ci.high[i, j]) if ci is not None else hi,
                            "cohen_d": _cohen_d(groups[names[i]], groups[names[j]]),
                            "p_value": p, "p_adjusted": p, "adjustment": "tukey_hsd"})
            return out
        except Exception:
            pass
    raw, stats_, extras = [], [], []
    for i, j in pairs:
        xa, xb = groups[names[i]], groups[names[j]]
        t, p = _stats.ttest_ind(xa, xb, equal_var=True)
        diff, lo, hi = _mean_diff_ci(xa, xb)
        stats_.append(float(t)); raw.append(float(p))
        extras.append({"mean_diff": diff, "ci95_low": lo, "ci95_high": hi,
                       "cohen_d": _cohen_d(xa, xb)})
    adj = _adjust_pvalues(raw, correction)
    for (i, j), t, p, pa, ex in zip(pairs, stats_, raw, adj, extras):
        out.append({"pair": [names[i], names[j]], "statistic": t,
                    "p_value": p, "p_adjusted": float(pa), "adjustment": correction, **ex})
    return out


def _posthoc_mannwhitney(groups, names, correction):
    _require("scipy")
    out = []
    pairs = _pairs(names)
    raw, stats_, extras = [], [], []
    for i, j in pairs:
        xa, xb = groups[names[i]], groups[names[j]]
        u, p = _stats.mannwhitneyu(xa, xb, alternative="two-sided")
        n1, n2 = len(xa), len(xb)
        r = float(1 - 2 * u / (n1 * n2)) if n1 and n2 else None
        stats_.append(float(u)); raw.append(float(p))
        extras.append({"median_diff": float(_np.median(xa) - _np.median(xb)),
                       "rank_biserial_r": r})
    adj = _adjust_pvalues(raw, correction)
    for (i, j), u, p, pa, ex in zip(pairs, stats_, raw, adj, extras):
        out.append({"pair": [names[i], names[j]], "statistic": u,
                    "p_value": p, "p_adjusted": float(pa), "adjustment": correction, **ex})
    return out


def correlation(df, columns=None, method="pearson", nan_policy="pairwise"):
    """Correlation matrix with p-values and 95% CIs (Pearson or Spearman).

    nan_policy='pairwise' (default) computes each pair on all rows where both
    values are present and reports n_pairs; 'listwise' drops any row with any
    missing value first. 95% CI uses the Fisher z transform (for Spearman this
    is an approximation based on n).
    """
    _require("pandas")
    _require("scipy")
    _require("numpy")
    cols = list(columns) if columns else [c for c in df.columns
                                          if _pd.api.types.is_numeric_dtype(df[c])]
    if len(cols) < 2:
        raise ValueError(f"correlation needs >=2 numeric columns, got {cols}")
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise ValueError(f"column(s) not found: {missing}; available: {list(df.columns)}")
    sub = df[cols].apply(_pd.to_numeric, errors="coerce")
    if nan_policy == "listwise":
        sub_used = sub.dropna()
        n_overall = len(sub_used)
    elif nan_policy == "pairwise":
        sub_used = sub
        n_overall = int(len(sub))
    else:
        raise ValueError("nan_policy must be 'pairwise' or 'listwise'")
    r_mat = _pd.DataFrame(index=cols, columns=cols, dtype=float)
    p_mat = _pd.DataFrame(index=cols, columns=cols, dtype=float)
    lo_mat = _pd.DataFrame(index=cols, columns=cols, dtype=float)
    hi_mat = _pd.DataFrame(index=cols, columns=cols, dtype=float)
    n_mat = _pd.DataFrame(index=cols, columns=cols, dtype=float)

    def _corr_pair(a, b):
        if nan_policy == "listwise":
            s = sub_used
        else:
            s = sub_used[[a, b]].dropna()
        n = len(s)
        if n < 3:
            return float("nan"), float("nan"), float("nan"), float("nan"), n
        if a == b:
            return 1.0, 0.0, 1.0, 1.0, n
        if method == "spearman":
            r, p = _stats.spearmanr(s[a], s[b])
        else:
            r, p = _stats.pearsonr(s[a], s[b])
        r = float(r)
        z = _np.arctanh(max(min(r, 0.999999), -0.999999))
        se = 1.0 / _np.sqrt(max(n - 3, 1))
        lo, hi = float(_np.tanh(z - 1.96 * se)), float(_np.tanh(z + 1.96 * se))
        return r, float(p), lo, hi, n

    for a in cols:
        for b in cols:
            r, p, lo, hi, n = _corr_pair(a, b)
            r_mat.loc[a, b] = r; p_mat.loc[a, b] = p
            lo_mat.loc[a, b] = lo; hi_mat.loc[a, b] = hi
            n_mat.loc[a, b] = n
    return {"method": method, "nan_policy": nan_policy, "n": int(n_overall),
            "n_pairs": n_mat, "r": r_mat, "p_value": p_mat,
            "ci95_low": lo_mat, "ci95_high": hi_mat}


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
    # --- diagnostics ---------------------------------------------------------
    diagnostics = {"note": "assumption checks for the linear model"}
    # residual normality (Shapiro-Wilk)
    if 3 <= len(resid) <= 5000 and float(_np.std(resid)) > 0:
        try:
            diagnostics["residual_shapiro_p"] = float(_stats.shapiro(resid).pvalue)
        except Exception:
            diagnostics["residual_shapiro_p"] = None
    else:
        diagnostics["residual_shapiro_p"] = None
    # Durbin-Watson
    denom = float(_np.sum(resid ** 2))
    if denom > 0 and len(resid) > 1:
        diagnostics["durbin_watson"] = float(_np.sum(_np.diff(resid) ** 2) / denom)
    else:
        diagnostics["durbin_watson"] = None
    # Breusch-Pagan LM test: regress squared residuals on X (with intercept)
    try:
        e2 = resid ** 2
        b2, *_ = _np.linalg.lstsq(Xd, e2, rcond=None)
        fit2 = Xd @ b2
        ss_res2 = float(_np.sum((e2 - fit2) ** 2))
        ss_tot2 = float(_np.sum((e2 - _np.mean(e2)) ** 2))
        r2_aux = 1 - ss_res2 / ss_tot2 if ss_tot2 > 0 else 0.0
        lm = float(n * max(r2_aux, 0.0))
        diagnostics["breusch_pagan_lm"] = lm
        diagnostics["breusch_pagan_df"] = int(len(features))
        diagnostics["breusch_pagan_p"] = float(1 - _stats.chi2.cdf(lm, df=max(len(features), 1)))
    except Exception:
        diagnostics["breusch_pagan_p"] = None
    # VIF for each feature (OLS of feature on the remaining features + intercept)
    vifs = {}
    for j, feat in enumerate(features):
        others = features[:j] + features[j + 1:]
        if not others:
            vifs[feat] = 1.0
            continue
        Xo = _np.column_stack([_np.ones(n), X[:, [features.index(o) for o in others]]])
        yj = X[:, j]
        bj, *_ = _np.linalg.lstsq(Xo, yj, rcond=None)
        fitj = Xo @ bj
        ssr = float(_np.sum((yj - fitj) ** 2))
        sst = float(_np.sum((yj - _np.mean(yj)) ** 2))
        r2j = 1 - ssr / sst if sst > 0 else 0.0
        vifs[feat] = float(1.0 / (1.0 - r2j)) if r2j < 1 else None
    diagnostics["vif"] = vifs
    diagnostics["condition_number"] = float(_np.linalg.cond(Xd)) if n > 0 else None
    diagnostics["max_vif"] = max([v for v in vifs.values() if v is not None], default=None)
    diagnostics["heteroscedastic_suspect"] = (
        diagnostics.get("breusch_pagan_p") is not None
        and diagnostics["breusch_pagan_p"] < 0.05)
    notes = []
    sp = diagnostics.get("residual_shapiro_p")
    if sp is not None and sp < 0.05:
        notes.append(f"残差 Shapiro-Wilk p={sp:.3g}<0.05，正态性存疑，系数推断/预测区间需谨慎")
    dw = diagnostics.get("durbin_watson")
    if dw is not None and dw < 1.5:
        notes.append(f"Durbin-Watson={dw:.2f}<1.5，提示残差可能存在正自相关（检查观测顺序/时间/分组）")
    bp = diagnostics.get("breusch_pagan_p")
    if bp is not None and bp < 0.05:
        notes.append(f"Breusch-Pagan p={bp:.3g}<0.05，提示异方差，可考虑稳健标准误或变量变换")
    mv = diagnostics.get("max_vif")
    if mv is not None and mv > 10:
        notes.append(f"max VIF={mv:.1f}>10，存在严重共线性，考虑删减/合并特征")
    elif mv is not None and mv > 5:
        notes.append(f"max VIF={mv:.1f}>5，中度共线性，关注系数不稳定性")
    cn = diagnostics.get("condition_number")
    if cn is not None and cn > 30:
        notes.append(f"条件数={cn:.1f}>30，设计矩阵病态风险")
    diagnostics["interpretation"] = notes
    return {"y": y, "features": features, "n": n, "r_squared": r2,
            "adjusted_r_squared": adj_r2, "residual_se": float(_np.sqrt(sigma2)),
            "rmse": float(_np.sqrt(_np.mean(resid ** 2))),
            "mae": float(_np.mean(_np.abs(resid))),
            "rank": rank, "rank_deficient": bool(rank_deficient),
            "coefficients": coefs, "diagnostics": diagnostics}


def compare_paired(df, before, after, alpha=0.05):
    """Paired comparison (wide format): paired t-test / Wilcoxon signed-rank.

    Checks normality of the differences (Shapiro-Wilk) before choosing the test,
    and reports effect size (Cohen's d_z or rank-biserial r) and 95% CI.
    """
    _require("pandas"); _require("numpy"); _require("scipy")
    missing = [c for c in (before, after) if c not in df.columns]
    if missing:
        raise ValueError(f"column(s) not found: {missing}; available: {list(df.columns)}")
    sub = df[[before, after]].apply(_pd.to_numeric, errors="coerce").dropna()
    n = len(sub)
    if n < 2:
        raise ValueError(f"compare_paired needs >=2 complete pairs, got {n}")
    x = sub[before].to_numpy(dtype=float)
    y = sub[after].to_numpy(dtype=float)
    d = y - x
    mean_diff = float(_np.mean(d))
    sd = float(_np.std(d, ddof=1))
    se = sd / _np.sqrt(n) if n > 0 else None
    tcrit = float(_stats.t.ppf(1 - alpha / 2, df=n - 1)) if n > 1 else None
    ci_low = mean_diff - tcrit * se if (tcrit is not None and se is not None) else None
    ci_high = mean_diff + tcrit * se if (tcrit is not None and se is not None) else None
    shapiro_p = None
    if 3 <= n <= 5000 and sd > 0:
        try:
            shapiro_p = float(_stats.shapiro(d).pvalue)
        except Exception:
            shapiro_p = None
    normal = shapiro_p is None or shapiro_p > alpha
    out = {"before": before, "after": after, "n_pairs": n,
           "mean_before": float(_np.mean(x)), "mean_after": float(_np.mean(y)),
           "mean_diff_after_minus_before": mean_diff,
           "median_diff_after_minus_before": float(_np.median(d)),
           "ci95_low": ci_low, "ci95_high": ci_high,
           "shapiro_diff_p": shapiro_p,
           "assumptions": {"normal_differences": bool(normal)}}
    if normal:
        t, p = _stats.ttest_rel(y, x)
        dz = float(mean_diff / sd) if sd > 0 else None
        out.update({"method": "paired t-test", "statistic": float(t),
                    "p_value": float(p), "effect_size": dz,
                    "effect_size_name": "cohen_dz"})
    else:
        nz = d[d != 0]
        if len(nz) == 0:
            out.update({"method": "Wilcoxon signed-rank", "statistic": 0.0,
                        "p_value": 1.0, "effect_size": 0.0,
                        "effect_size_name": "rank_biserial_r"})
        else:
            try:
                res = _stats.wilcoxon(d, alternative="two-sided")
                w, p = float(res.statistic), float(res.pvalue)
            except Exception:
                w, p = float("nan"), float("nan")
            ranks = _stats.rankdata(_np.abs(nz))
            w_pos = float(_np.sum(ranks[nz > 0]))
            w_neg = float(_np.sum(ranks[nz < 0]))
            r = (w_pos - w_neg) / (w_pos + w_neg) if (w_pos + w_neg) > 0 else None
            out.update({"method": "Wilcoxon signed-rank", "statistic": w,
                        "p_value": p, "effect_size": float(r) if r is not None else None,
                        "effect_size_name": "rank_biserial_r"})
    out["conclusion"] = _conclusion(out, alpha)
    return out


def categorical_association(df, row, col, alpha=0.05):
    """Chi-square test of independence (Fisher exact for 2x2 with small expected)."""
    _require("pandas"); _require("numpy"); _require("scipy")
    missing = [c for c in (row, col) if c not in df.columns]
    if missing:
        raise ValueError(f"column(s) not found: {missing}; available: {list(df.columns)}")
    sub = df[[row, col]].dropna()
    if len(sub) < 2:
        raise ValueError("categorical_association needs >=2 complete rows")
    table = _pd.crosstab(sub[row], sub[col])
    if table.shape[0] < 2 or table.shape[1] < 2:
        raise ValueError(f"need >=2 levels in both variables, got table shape {table.shape}")
    chi2, p, dof, expected = _stats.chi2_contingency(table.to_numpy(), correction=False)
    n = int(table.to_numpy().sum())
    min_exp = float(_np.min(expected))
    method = "chi-square test of independence"
    fisher_p = None
    if min_exp < 5 and table.shape == (2, 2):
        _, fisher_p = _stats.fisher_exact(table.to_numpy())
        p = float(fisher_p)
        method = "Fisher exact test (2x2, expected < 5)"
    v = float(_np.sqrt(chi2 / (n * (min(table.shape) - 1)))) if n > 0 and min(table.shape) > 1 else None
    return {"row": row, "col": col, "n": n,
            "contingency": {str(k): {str(kk): int(vv) for kk, vv in row_.items()}
                            for k, row_ in table.to_dict().items()},
            "method": method, "chi2": float(chi2), "dof": int(dof),
            "p_value": float(p), "fisher_exact_p": fisher_p,
            "cramers_v": v, "min_expected": min_exp,
            "warning": None if min_exp >= 5 else "some expected counts < 5; interpret with care",
            "conclusion": _conclusion({"p_value": float(p)}, alpha)}


def merge_with_report(left, right, on, how="inner", suffixes=("_left", "_right")):
    """Merge two tables keyed by `on` and report key quality / unmatched rows."""
    _require("pandas")
    keys = [on] if isinstance(on, str) else list(on)
    for name, df in (("left", left), ("right", right)):
        miss = [k for k in keys if k not in df.columns]
        if miss:
            raise ValueError(f"{name} table missing key column(s): {miss}")
    lk = set(map(tuple, left[keys].dropna().astype(str).to_numpy()))
    rk = set(map(tuple, right[keys].dropna().astype(str).to_numpy()))
    left_only = len(lk - rk)
    right_only = len(rk - lk)
    # duplicate key rows (within the join keys)
    left_dup = int(left.duplicated(subset=keys).sum()) if left[keys].notna().all().all() else None
    right_dup = int(right.duplicated(subset=keys).sum()) if right[keys].notna().all().all() else None
    merged = left.merge(right, on=keys, how=how, suffixes=suffixes)
    report = {"on": keys, "how": how, "left_rows": len(left), "right_rows": len(right),
              "merged_rows": len(merged), "left_only_keys": left_only,
              "right_only_keys": right_only, "left_duplicate_key_rows": left_dup,
              "right_duplicate_key_rows": right_dup}
    return {"merged": merged, "report": report}


# ---------------------------------------------------------------------------
# Classification and clustering (numpy-only deterministic helpers)
# ---------------------------------------------------------------------------

def _as_xy(df, target, features):
    _require("pandas"); _require("numpy")
    features = list(features)
    missing = [c for c in [target] + features if c not in df.columns]
    if missing:
        raise ValueError(f"column(s) not found: {missing}; available: {list(df.columns)}")
    non_num = [c for c in features if not _pd.api.types.is_numeric_dtype(df[c])]
    if non_num:
        raise ValueError(f"features must be numeric; encode categorical columns first: {non_num}")
    sub = df[[target] + features].dropna()
    if len(sub) < 4:
        raise ValueError(f"need >=4 complete rows, got {len(sub)}")
    X = sub[features].to_numpy(dtype=float)
    y = sub[target].astype(str).to_numpy()
    return X, y, features


def stratified_split(y, test_size=0.2, random_state=42):
    """Return (train_idx, test_idx) with per-class stratification."""
    _require("numpy")
    y = _np.asarray(y)
    rs = _np.random.RandomState(random_state)
    train, test = [], []
    for cls in _np.unique(y):
        idx = _np.where(y == cls)[0]
        rs.shuffle(idx)
        n_test = int(round(len(idx) * test_size))
        n_test = max(1, n_test) if len(idx) > 1 else 0
        n_test = min(n_test, len(idx) - 1) if len(idx) > 1 else 0
        test.extend(idx[:n_test].tolist())
        train.extend(idx[n_test:].tolist())
    return _np.array(sorted(train)), _np.array(sorted(test))


def standardize(X, return_stats=False):
    """Standardize columns to zero mean / unit std (ddof=1); zero-variance columns stay 0."""
    _require("numpy")
    X = _np.asarray(X, dtype=float)
    mean = _np.nanmean(X, axis=0)
    std = _np.nanstd(X, axis=0, ddof=1)
    std_safe = _np.where(std > 0, std, 1.0)
    Z = (X - mean) / std_safe
    return (Z, {"mean": mean, "std": std}) if return_stats else Z


def _knn_predict(X_train, y_train, X_test, k=5):
    _require("numpy")
    d = ((X_test[:, None, :] - X_train[None, :, :]) ** 2).sum(axis=2)
    kk = int(max(1, min(k, len(X_train))))
    preds = []
    for i in range(len(X_test)):
        order = _np.argsort(d[i])[:kk]
        labs, counts = _np.unique(y_train[order], return_counts=True)
        best = labs[counts == counts.max()]
        if len(best) == 1:
            preds.append(best[0])
        else:  # tie-break by smallest distance among tied labels
            for o in order:
                if y_train[o] in best:
                    preds.append(y_train[o]); break
    return _np.array(preds)


def _sigmoid(z):
    _require("numpy")
    out = _np.empty_like(z, dtype=float)
    pos = z >= 0
    out[pos] = 1.0 / (1.0 + _np.exp(-z[pos]))
    ez = _np.exp(z[~pos])
    out[~pos] = ez / (1.0 + ez)
    return out


def _fit_binary_logistic(X, y, l2=1e-4, max_iter=200, tol=1e-7):
    _require("numpy")
    n, p = X.shape
    Xb = _np.column_stack([_np.ones(n), X])
    w = _np.zeros(p + 1)
    reg = _np.eye(p + 1) * l2
    reg[0, 0] = 0.0
    for _ in range(max_iter):
        p_hat = _sigmoid(Xb @ w)
        g = Xb.T @ (p_hat - y) + reg @ w
        W = _np.clip(p_hat * (1 - p_hat), 1e-8, None)
        H = Xb.T @ (W[:, None] * Xb) + reg
        try:
            step = _np.linalg.solve(H, g)
        except Exception:
            step = _np.linalg.pinv(H) @ g
        w_new = w - step
        if _np.max(_np.abs(w_new - w)) < tol:
            w = w_new
            break
        w = w_new
    return w


def _predict_logistic(X, classes, weights):
    _require("numpy")
    n = X.shape[0]
    Xb = _np.column_stack([_np.ones(n), X])
    probs = _np.column_stack([_sigmoid(Xb @ w) for w in weights])
    return classes[probs.argmax(axis=1)], probs


def _auc_binary(y_true_bin, scores):
    """ROC-AUC via the Mann-Whitney rank formula (ties handled by average ranks)."""
    _require("numpy"); _require("scipy")
    y = _np.asarray(y_true_bin).astype(int)
    s = _np.asarray(scores, dtype=float)
    n1 = int(y.sum()); n0 = int(len(y) - n1)
    if n1 == 0 or n0 == 0:
        return None
    ranks = _stats.rankdata(s)
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def classification_metrics(y_true, y_pred):
    """Accuracy, confusion matrix, per-class precision/recall/F1, macro/weighted F1."""
    _require("numpy")
    y_true = _np.asarray(y_true).astype(str)
    y_pred = _np.asarray(y_pred).astype(str)
    labels = sorted(set(y_true.tolist()) | set(y_pred.tolist()))
    n = len(y_true)
    cm = _np.zeros((len(labels), len(labels)), dtype=int)
    idx = {l: i for i, l in enumerate(labels)}
    for t, p in zip(y_true, y_pred):
        cm[idx[t], idx[p]] += 1
    per_class = []
    for i, l in enumerate(labels):
        tp = int(cm[i, i]); fp = int(cm[:, i].sum() - tp); fn = int(cm[i, :].sum() - tp)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
        per_class.append({"label": l, "precision": float(prec), "recall": float(rec),
                          "f1": float(f1), "support": int(cm[i, :].sum())})
    macro_f1 = float(_np.mean([c["f1"] for c in per_class])) if per_class else 0.0
    support = _np.array([c["support"] for c in per_class], dtype=float)
    weighted_f1 = float(_np.sum(support * _np.array([c["f1"] for c in per_class])) / support.sum()) if support.sum() > 0 else 0.0
    return {"n": int(n), "accuracy": float(_np.trace(cm) / n) if n else None,
            "labels": labels, "confusion_matrix": cm.tolist(),
            "confusion_matrix_note": "rows = true labels, columns = predicted labels",
            "per_class": per_class, "macro_f1": macro_f1, "weighted_f1": weighted_f1}


def train_test_evaluate_classifier(df, target, features, method="knn",
                                   test_size=0.2, random_state=42, k=5,
                                   l2=1e-4, standardize_features=True):
    """Stratified train/test split, k-NN or logistic regression (one-vs-rest), metrics.

    Returns a dict containing accuracy, confusion matrix, per-class precision/
    recall/F1, macro/weighted F1 and split sizes. Deterministic for a given seed.
    """
    _require("numpy")
    X, y, features = _as_xy(df, target, features)
    tr, te = stratified_split(y, test_size=test_size, random_state=random_state)
    if len(tr) == 0 or len(te) == 0:
        raise ValueError("stratified split produced an empty train or test set")
    Xtr, Xte, ytr, yte = X[tr], X[te], y[tr], y[te]
    stats = None
    if standardize_features:
        Xtr, stats = standardize(Xtr, return_stats=True)
        Xte = (Xte - stats["mean"]) / _np.where(stats["std"] > 0, stats["std"], 1.0)
    if method == "knn":
        pred = _knn_predict(Xtr, ytr, Xte, k=k)
        params = {"k": int(k), "standardized": bool(standardize_features)}
        extra = {}
    elif method in ("logistic", "logistic_regression"):
        classes = _np.unique(ytr)
        if len(classes) < 2:
            raise ValueError("logistic regression needs >=2 classes in the training set")
        weights = []
        for cls in classes:
            yy = (ytr == cls).astype(float)
            weights.append(_fit_binary_logistic(Xtr, yy, l2=l2))
        pred, proba = _predict_logistic(Xte, classes, weights)
        params = {"l2": l2, "standardized": bool(standardize_features),
                  "multiclass": "one-vs-rest" if len(classes) > 2 else "binary"}
        extra = {"logistic_coefficients": {
            "classes": [str(c) for c in classes.tolist()],
            "terms": ["intercept"] + [str(f) for f in features],
            "weights": [[float(x) for x in w] for w in weights],
            "note": "standardized coefficients" if standardize_features else "raw-scale coefficients"}}
        if len(classes) == 2:
            extra["roc_auc"] = _auc_binary((yte == classes[1]).astype(int), proba[:, 1])
            extra["roc_auc_positive_label"] = str(classes[1])
            extra["test_probabilities"] = [float(x) for x in proba[:, 1]]
            extra["test_labels"] = [str(x) for x in yte.tolist()]
            extra["test_classes"] = [str(c) for c in classes.tolist()]
        else:
            aucs = [_auc_binary((yte == c).astype(int), proba[:, j])
                    for j, c in enumerate(classes)]
            aucs = [a for a in aucs if a is not None]
            extra["roc_auc_macro_ovr"] = float(_np.mean(aucs)) if aucs else None
    else:
        raise ValueError(f"unknown method {method!r} (use 'knn' or 'logistic')")
    metrics = classification_metrics(yte, pred)
    return {"target": target, "features": features, "method": method,
            "params": params, "n_total": int(len(y)),
            "n_train": int(len(tr)), "n_test": int(len(te)),
            "split": {"test_size": test_size, "random_state": random_state, "stratified": True},
            **metrics, **extra}


def cross_validate_classifier(df, target, features, method="knn", folds=5,
                              random_state=42, k=5, l2=1e-4,
                              standardize_features=True):
    """Stratified k-fold cross-validation; returns per-fold and mean±sd metrics."""
    _require("numpy")
    X, y, features = _as_xy(df, target, features)
    rs = _np.random.RandomState(random_state)
    fold_ids = _np.empty(len(y), dtype=int)
    for cls in _np.unique(y):
        idx = _np.where(y == cls)[0]
        rs.shuffle(idx)
        for j, ii in enumerate(idx):
            fold_ids[ii] = j % folds
    accs, f1s, aucs, details = [], [], [], []
    for f in range(folds):
        te = _np.where(fold_ids == f)[0]
        tr = _np.where(fold_ids != f)[0]
        if len(te) == 0 or len(tr) == 0:
            continue
        Xtr, Xte, ytr, yte = X[tr], X[te], y[tr], y[te]
        if standardize_features:
            Xtr, st = standardize(Xtr, return_stats=True)
            Xte = (Xte - st["mean"]) / _np.where(st["std"] > 0, st["std"], 1.0)
        if method == "knn":
            pred = _knn_predict(Xtr, ytr, Xte, k=k)
            params = {"k": int(k)}
        elif method in ("logistic", "logistic_regression"):
            classes = _np.unique(ytr)
            weights = [_fit_binary_logistic(Xtr, (ytr == c).astype(float), l2=l2) for c in classes]
            pred, proba = _predict_logistic(Xte, classes, weights)
            params = {"l2": l2}
            if len(classes) == 2:
                a = _auc_binary((yte == classes[1]).astype(int), proba[:, 1])
                if a is not None:
                    aucs.append(a)
        else:
            raise ValueError(f"unknown method {method!r} (use 'knn' or 'logistic')")
        m = classification_metrics(yte, pred)
        accs.append(m["accuracy"]); f1s.append(m["macro_f1"])
        details.append({"fold": f, "n_test": int(len(te)),
                        "accuracy": m["accuracy"], "macro_f1": m["macro_f1"]})
    if not accs:
        raise ValueError("cross-validation produced no valid folds")
    return {"target": target, "features": features, "method": method, "folds": folds,
            "random_state": random_state, "params": params,
            "accuracy_mean": float(_np.mean(accs)), "accuracy_sd": float(_np.std(accs, ddof=1)) if len(accs) > 1 else 0.0,
            "macro_f1_mean": float(_np.mean(f1s)), "macro_f1_sd": float(_np.std(f1s, ddof=1)) if len(f1s) > 1 else 0.0,
            "roc_auc_mean": float(_np.mean(aucs)) if aucs else None,
            "roc_auc_sd": float(_np.std(aucs, ddof=1)) if len(aucs) > 1 else (0.0 if aucs else None),
            "fold_details": details}


def silhouette_score(X, labels):
    """Mean silhouette coefficient (sampled deterministic subset if n > 1500)."""
    _require("numpy"); _require("scipy")
    X = _np.asarray(X, dtype=float)
    labels = _np.asarray(labels)
    n = len(X)
    if n < 3 or len(_np.unique(labels)) < 2:
        return None
    idx = _np.arange(n)
    if n > 1500:
        idx = _np.random.RandomState(0).choice(n, 1500, replace=False)
        X = X[idx]; labels = labels[idx]
    D = _dist_matrix(X)
    s = _np.zeros(len(X))
    for i in range(len(X)):
        same = labels == labels[i]
        same[i] = False
        if same.sum() == 0:
            s[i] = 0.0
            continue
        a = float(D[i, same].mean())
        b = None
        for c in _np.unique(labels):
            if c == labels[i]:
                continue
            mask = labels == c
            if mask.sum() == 0:
                continue
            val = float(D[i, mask].mean())
            b = val if b is None else min(b, val)
        s[i] = (b - a) / max(a, b) if (a is not None and b is not None and max(a, b) > 0) else 0.0
    return float(_np.mean(s))


def _dist_matrix(X):
    _require("numpy")
    X = _np.asarray(X, dtype=float)
    # chunked Euclidean distance to limit memory on large n
    n = len(X)
    D = _np.zeros((n, n), dtype=float)
    for start in range(0, n, 512):
        end = min(start + 512, n)
        diff = X[start:end, None, :] - X[None, :, :]
        D[start:end] = _np.sqrt((diff ** 2).sum(axis=2))
    return D


def kmeans(df, features, n_clusters=3, n_init=10, max_iter=300,
           random_state=42, standardize_features=True):
    """Deterministic k-means (k-means++ init, best of n_init), silhouette, centroids."""
    _require("pandas"); _require("numpy")
    df = df.copy()
    features = list(features)
    missing = [c for c in features if c not in df.columns]
    if missing:
        raise ValueError(f"column(s) not found: {missing}; available: {list(df.columns)}")
    non_num = [c for c in features if not _pd.api.types.is_numeric_dtype(df[c])]
    if non_num:
        raise ValueError(f"features must be numeric: {non_num}")
    mask = df[features].notna().all(axis=1)
    sub = df.loc[mask, features]
    X = sub.to_numpy(dtype=float)
    n = len(X)
    if n < n_clusters or n_clusters < 2:
        raise ValueError(f"kmeans needs n >= n_clusters >= 2 (n={n}, k={n_clusters})")
    if standardize_features:
        Z, st = standardize(X, return_stats=True)
    else:
        Z = X; st = {"mean": _np.zeros(X.shape[1]), "std": _np.ones(X.shape[1])}
    rs = _np.random.RandomState(random_state)
    best = None
    for _ in range(max(1, n_init)):
        # k-means++ init
        centers = [Z[rs.randint(n)]]
        for _c in range(1, n_clusters):
            d2 = _np.min(((Z[:, None, :] - _np.array(centers)[None, :, :]) ** 2).sum(axis=2), axis=1)
            probs = d2 / d2.sum() if d2.sum() > 0 else _np.ones(n) / n
            centers.append(Z[rs.choice(n, p=probs)])
        C = _np.array(centers)
        labels = _np.zeros(n, dtype=int)
        for _it in range(max_iter):
            D = ((Z[:, None, :] - C[None, :, :]) ** 2).sum(axis=2)
            new_labels = D.argmin(axis=1)
            if _np.array_equal(new_labels, labels):
                break
            labels = new_labels
            for k in range(n_clusters):
                m = labels == k
                if m.any():
                    C[k] = Z[m].mean(axis=0)
        inertia = float(_np.sum(_np.min(((Z[:, None, :] - C[None, :, :]) ** 2).sum(axis=2), axis=1)))
        if best is None or inertia < best[0]:
            best = (inertia, labels.copy(), C.copy())
    inertia, labels, C = best
    sil = silhouette_score(Z, labels)
    centroids_orig = C * st["std"] + st["mean"]
    label_series = _pd.Series([None] * len(df), index=df.index, dtype=object)
    label_series.loc[sub.index] = labels.tolist()
    sizes = {str(k): int((labels == k).sum()) for k in range(n_clusters)}
    return {"features": features, "n_clusters": int(n_clusters), "n_used": int(n),
            "n_dropped_missing": int(len(df) - n), "random_state": random_state,
            "standardized": bool(standardize_features), "inertia": inertia,
            "silhouette": sil, "cluster_sizes": sizes,
            "centroids_standardized": C.tolist(),
            "centroids_original": centroids_orig.tolist(),
            "labels": label_series.tolist(),
            "labels_note": "aligned to df.index order; None where a feature was missing"}


def elbow_curve(df, features, k_range=range(2, 9), random_state=42,
                standardize_features=True, compute_silhouette=True, n_init=10):
    """KMeans inertia (and optionally silhouette) for each k in k_range."""
    out = []
    for k in list(k_range):
        res = kmeans(df, features, n_clusters=k, random_state=random_state,
                     standardize_features=standardize_features, n_init=n_init)
        item = {"k": int(k), "inertia": res["inertia"], "silhouette": res["silhouette"]}
        out.append(item)
    return out


def cluster_profile(df, labels, features=None, alpha=0.05):
    """Per-cluster feature profile: n, mean, sd and 95% CI per numeric feature."""
    _require("pandas"); _require("numpy"); _require("scipy")
    if features is None:
        features = [c for c in df.columns if _pd.api.types.is_numeric_dtype(df[c])]
    features = list(features)
    lab = _pd.Series(labels, index=df.index) if not isinstance(labels, _pd.Series) else labels.reindex(df.index)
    out = {}
    for k in sorted({str(x) for x in lab.dropna().tolist()}):
        mask = lab.astype(str) == k
        sub = df.loc[mask, features]
        prof = {}
        for c in features:
            x = _pd.to_numeric(sub[c], errors="coerce").dropna().to_numpy(dtype=float)
            n = len(x)
            if n == 0:
                prof[str(c)] = {"n": 0, "mean": None, "sd": None, "ci95_low": None, "ci95_high": None}
                continue
            mean = float(_np.mean(x)); sd = float(_np.std(x, ddof=1)) if n > 1 else None
            lo = hi = None
            if n > 1 and sd is not None:
                tcrit = float(_stats.t.ppf(1 - alpha / 2, df=n - 1))
                se = sd / _np.sqrt(n)
                lo, hi = mean - tcrit * se, mean + tcrit * se
            prof[str(c)] = {"n": n, "mean": mean, "sd": sd, "ci95_low": lo, "ci95_high": hi}
        out[k] = {"n": int(mask.sum()), "features": prof}
    return {"features": [str(c) for c in features], "clusters": out}


def pca_transform(df, features, n_components=2, standardize_features=True):
    """PCA via SVD on complete rows: explained variance ratio, scores, loadings.

    Returns a JSON-safe dict (scores as list of lists aligned to complete rows).
    """
    _require("pandas"); _require("numpy")
    features = list(features)
    missing = [c for c in features if c not in df.columns]
    if missing:
        raise ValueError(f"column(s) not found: {missing}; available: {list(df.columns)}")
    sub = df[features].apply(_pd.to_numeric, errors="coerce").dropna()
    if len(sub) < 2 or len(features) < 1:
        raise ValueError("pca_transform needs >=2 complete rows and >=1 feature")
    X = sub.to_numpy(dtype=float)
    Z = standardize(X) if standardize_features else (X - X.mean(axis=0))
    U, S, Vt = _np.linalg.svd(Z, full_matrices=False)
    k = int(max(1, min(n_components, len(S))))
    total_var = float(_np.sum(S ** 2))
    evr = (S ** 2) / total_var if total_var > 0 else _np.zeros_like(S)
    scores = U[:, :k] * S[:k]
    return {"features": [str(f) for f in features], "n": int(len(sub)),
            "n_components": k, "standardized": bool(standardize_features),
            "explained_variance_ratio": [float(x) for x in evr[:k]],
            "cumulative_explained": float(_np.sum(evr[:k])),
            "scores": scores.tolist(), "loadings": Vt[:k].T.tolist()}


# ---------------------------------------------------------------------------
# Plotting
# ---------------------------------------------------------------------------

_CJK_FONTS = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "WenQuanYi Zen Hei",
              "PingFang SC", "Arial Unicode MS", "DejaVu Sans"]
_CJK_STATE = {"checked": False, "available": None, "warned": False}


def _ensure_plot_style():
    if _plt is None:
        return
    try:
        current = list(_plt.rcParams.get("font.sans-serif", []))
        merged = current + [f for f in _CJK_FONTS if f not in current]
        _plt.rcParams["font.sans-serif"] = merged
        _plt.rcParams["axes.unicode_minus"] = False
        if not _CJK_STATE["checked"]:
            _CJK_STATE["checked"] = True
            try:
                from matplotlib import font_manager
                names = {f.name for f in font_manager.fontManager.ttflist}
                _CJK_STATE["available"] = any(n in names for n in _CJK_FONTS[:-1])
            except Exception:
                _CJK_STATE["available"] = None
    except Exception:
        pass


def _warn_if_cjk_missing(fig):
    """Warn once when Chinese text is drawn but no CJK font is installed."""
    if _CJK_STATE.get("warned") or _CJK_STATE.get("available") is not False:
        return
    try:
        texts = []
        for ax in fig.axes:
            texts.append(ax.get_title()); texts.append(ax.get_xlabel()); texts.append(ax.get_ylabel())
            texts += [t.get_text() for t in ax.get_xticklabels() + ax.get_yticklabels() + ax.texts]
        if any(any(ord(ch) > 127 for ch in str(t)) for t in texts):
            _CJK_STATE["warned"] = True
            print("[datasteps] warn: no CJK font found; Chinese labels may render as boxes. "
                  "Install a CJK font or use ASCII column labels.", file=sys.stderr)
    except Exception:
        pass


def _save_csv(df, out, suffix=""):
    base = os.path.splitext(out)[0] + suffix + ".csv"
    os.makedirs(os.path.dirname(base) or ".", exist_ok=True)
    df.to_csv(base, index=False)
    return base


def _save_fig(fig, out, data=None, data_suffix="_data"):
    """Save figure and (when data is given) the exact plotted values as CSV.

    Accepts relative filenames such as 'fig.png' (directory defaults to '.').
    Returns the figure path; the CSV path is <stem><data_suffix>.csv.
    """
    _require("matplotlib")
    _ensure_plot_style()
    _warn_if_cjk_missing(fig)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    try:
        fig.savefig(out, dpi=120, bbox_inches="tight")
    finally:
        _plt.close(fig)
    if data is not None:
        try:
            _save_csv(data, out, data_suffix)
        except Exception as e:  # do not fail a figure because of sidecar CSV
            print(f"[datasteps] warn: could not save plot data CSV: {e}", file=sys.stderr)
    return out


def plot_group_comparison(df, group, value, out, save_data=True):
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
    for i, d in enumerate(data):
        jx = _np.random.RandomState(0).normal(i + 1, 0.04, size=len(d))
        ax.scatter(jx, d, s=10, alpha=0.4, color="black", linewidths=0)
    ax.set_xlabel(str(group))
    ax.set_ylabel(str(value))
    ax.set_title(f"{value} by {group} (total n={len(v)})")
    pd_df = _pd.DataFrame({str(group): g_str.values, str(value): v.values}) if save_data else None
    return _save_fig(fig, out, data=pd_df)


def plot_distribution(df, column, out, bins="auto", save_data=True):
    _require("pandas")
    _require("matplotlib")
    x = _pd.to_numeric(df[column], errors="coerce").dropna()
    fig, ax = _plt.subplots(figsize=(7, 4))
    ax.hist(x, bins=bins, color="#9ecae1", edgecolor="white")
    ax.set_xlabel(str(column))
    ax.set_ylabel("count")
    ax.set_title(f"Distribution of {column} (n={len(x)})")
    pd_df = _pd.DataFrame({str(column): x.values}) if save_data else None
    return _save_fig(fig, out, data=pd_df)


def plot_scatter(df, x, y, out, color_by=None, save_data=True, show_trend=True):
    _require("pandas")
    _require("matplotlib")
    need = [x, y] + ([color_by] if color_by else [])
    missing = [c for c in need if c not in df.columns]
    if missing:
        raise ValueError(f"column(s) not found: {missing}; available: {list(df.columns)}")
    sub_all = df[need].dropna()
    fig, ax = _plt.subplots(figsize=(7, 5))
    if color_by is not None:
        # dropna=False keeps rows whose group label is missing (labelled as 'NA')
        for name, sub in sub_all.groupby(color_by, dropna=False):
            ax.scatter(sub[x], sub[y], s=14, alpha=0.6, label=f"{name} (n={len(sub)})")
        ax.legend(title=str(color_by))
    else:
        ax.scatter(sub_all[x], sub_all[y], s=14, alpha=0.6)
    # optional linear trend + Pearson annotation when both axes are numeric
    subtitle = f"n={len(sub_all)}"
    if show_trend and _pd.api.types.is_numeric_dtype(sub_all[x]) and _pd.api.types.is_numeric_dtype(sub_all[y]):
        xs = _pd.to_numeric(sub_all[x], errors="coerce").to_numpy(dtype=float)
        ys = _pd.to_numeric(sub_all[y], errors="coerce").to_numpy(dtype=float)
        ok = ~(_np.isnan(xs) | _np.isnan(ys))
        if ok.sum() >= 3 and _np.std(xs[ok]) > 0:
            k, b = _np.polyfit(xs[ok], ys[ok], 1)
            grid = _np.linspace(xs[ok].min(), xs[ok].max(), 50)
            ax.plot(grid, k * grid + b, color="#e6550d", lw=1.5, label="linear fit")
            r, p = _stats.pearsonr(xs[ok], ys[ok])
            subtitle += f", r={r:.3f}, p={p:.3g}"
            ax.legend(loc="best")
    ax.set_xlabel(str(x))
    ax.set_ylabel(str(y))
    ax.set_title(f"{y} vs {x} ({subtitle})")
    return _save_fig(fig, out, data=sub_all if save_data else None)


def plot_correlation_heatmap(df, columns=None, out=None, method="pearson", save_data=True):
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
    if out is None:
        return fig
    if save_data:
        try:
            _save_csv(corr["r"], out, "_corr_r")
            _save_csv(corr["p_value"], out, "_corr_p")
            _save_csv(corr["n_pairs"], out, "_corr_n")
        except Exception as e:
            print(f"[datasteps] warn: could not save correlation CSV: {e}", file=sys.stderr)
    return _save_fig(fig, out)


def plot_bar_error(df, group, value, out, error="ci95", save_data=True):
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
    data_df = _pd.DataFrame([{"group": n, "n": desc[n]["n"], "mean": desc[n]["mean"],
                              "sd": desc[n]["sd"], "ci95_low": desc[n]["ci95_low"],
                              "ci95_high": desc[n]["ci95_high"], "error_used": e}
                             for n, e in zip(names, err)]) if save_data else None
    return _save_fig(fig, out, data=data_df)


def plot_time_series(df, time_col, value_col, out, color_by=None, save_data=True):
    """Line plot of a numeric column over a parsed datetime column."""
    _require("pandas"); _require("matplotlib")
    need = [time_col, value_col] + ([color_by] if color_by else [])
    missing = [c for c in need if c not in df.columns]
    if missing:
        raise ValueError(f"column(s) not found: {missing}; available: {list(df.columns)}")
    sub = df[need].copy()
    sub[time_col] = _pd.to_datetime(sub[time_col], errors="coerce")
    sub[value_col] = _pd.to_numeric(sub[value_col], errors="coerce")
    sub = sub.dropna(subset=[time_col, value_col]).sort_values(time_col)
    fig, ax = _plt.subplots(figsize=(8, 4.5))
    if color_by is not None:
        for name, g in sub.groupby(color_by, dropna=False):
            ax.plot(g[time_col], g[value_col], marker="o", ms=3, lw=1.3, label=f"{name} (n={len(g)})")
        ax.legend(title=str(color_by), fontsize=8)
    else:
        ax.plot(sub[time_col], sub[value_col], marker="o", ms=3, lw=1.4, color="#1f77b4")
    ax.set_xlabel(str(time_col))
    ax.set_ylabel(str(value_col))
    ax.set_title(f"{value_col} over {time_col} (n={len(sub)})")
    fig.autofmt_xdate()
    return _save_fig(fig, out, data=sub if save_data else None)


def plot_roc_curve(y_true, y_score, out, pos_label=None, save_data=True):
    """ROC curve + AUC for binary labels; returns dict with auc and figure path."""
    _require("numpy"); _require("pandas"); _require("matplotlib")
    y = _pd.Series(y_true).astype(str).to_numpy()
    s = _pd.Series(y_score).astype(float).dropna()
    y = _pd.Series(y).loc[s.index].to_numpy()
    classes = sorted(set(y.tolist()))
    if len(classes) != 2:
        raise ValueError(f"plot_roc_curve needs exactly 2 classes, got {classes}")
    pos = str(pos_label) if pos_label is not None else classes[-1]
    if pos not in classes:
        raise ValueError(f"pos_label {pos!r} not in {classes}")
    yb = (y == pos).astype(int)
    npos = int(yb.sum()); nneg = int(len(yb) - npos)
    if npos == 0 or nneg == 0:
        raise ValueError("ROC needs both positive and negative examples")
    auc = _auc_binary(yb, s.to_numpy())
    order = _np.argsort(-s.to_numpy(), kind="mergesort")
    yb_s = yb[order]
    tp = _np.cumsum(yb_s == 1); fp = _np.cumsum(yb_s == 0)
    tpr = _np.concatenate([[0.0], tp / npos]); fpr = _np.concatenate([[0.0], fp / nneg])
    th = _np.concatenate([[float("inf")], s.to_numpy()[order]])
    fig, ax = _plt.subplots(figsize=(5.5, 5))
    ax.plot(fpr, tpr, lw=2, color="#d62728", label=f"AUC = {auc:.3f}")
    ax.plot([0, 1], [0, 1], ls="--", color="gray", lw=1)
    ax.set_xlabel("False positive rate"); ax.set_ylabel("True positive rate")
    ax.set_title(f"ROC curve (positive={pos}, n={len(y)})")
    ax.legend(loc="lower right")
    data = _pd.DataFrame({"fpr": fpr, "tpr": tpr, "threshold": th}) if save_data else None
    _save_fig(fig, out, data=data)
    return {"auc": auc, "positive_label": pos, "n": int(len(y)), "figure": out}


def plot_pca(df, features, out, color_by=None, standardize_features=True, save_data=True):
    """PCA score scatter (PC1 vs PC2) with explained variance labels; returns pca dict summary."""
    _require("pandas"); _require("matplotlib")
    features = list(features)
    sub = df[features + ([color_by] if color_by else [])].copy()
    sub[features] = sub[features].apply(_pd.to_numeric, errors="coerce")
    keep = sub[features].notna().all(axis=1)
    if keep.sum() < 2:
        raise ValueError("plot_pca needs >=2 complete rows")
    pca = pca_transform(sub.loc[keep], features, n_components=2,
                       standardize_features=standardize_features)
    scores = _pd.DataFrame(pca["scores"], columns=[f"PC{i+1}" for i in range(pca["n_components"])],
                           index=sub.index[keep])
    fig, ax = _plt.subplots(figsize=(6.5, 5))
    if color_by is not None:
        groups = sub.loc[keep, color_by].astype(str)
        for name in sorted(groups.unique()):
            m = groups == name
            ax.scatter(scores.loc[m, "PC1"], scores.loc[m, "PC2"], s=16, alpha=0.65,
                       label=f"{name} (n={int(m.sum())})")
        ax.legend(title=str(color_by), fontsize=8)
    else:
        ax.scatter(scores["PC1"], scores["PC2"], s=16, alpha=0.65)
    ev = pca["explained_variance_ratio"]
    ax.set_xlabel(f"PC1 ({100 * ev[0]:.1f}% var)")
    ax.set_ylabel(f"PC2 ({100 * ev[1]:.1f}% var)" if len(ev) > 1 else "PC2")
    ax.set_title(f"PCA scores (n={pca['n']}, features={len(features)})")
    data = scores.copy()
    if color_by is not None:
        data[str(color_by)] = sub.loc[keep, color_by].astype(str).values
    _save_fig(fig, out, data=data if save_data else None)
    return {"explained_variance_ratio": ev, "n": pca["n"],
            "cumulative_explained": pca["cumulative_explained"], "figure": out}


def plot_residual_diagnostics(df, y, features, out, save_data=True):
    """Two-panel residual diagnostics: residuals vs fitted, Normal Q-Q plot."""
    _require("pandas"); _require("numpy"); _require("scipy"); _require("matplotlib")
    features = list(features)
    missing = [c for c in [y] + features if c not in df.columns]
    if missing:
        raise ValueError(f"column(s) not found: {missing}; available: {list(df.columns)}")
    sub = df[[y] + features].apply(_pd.to_numeric, errors="coerce").dropna()
    if len(sub) <= len(features) + 1:
        raise ValueError("not enough complete rows for residual diagnostics")
    Y = sub[y].to_numpy(dtype=float)
    X = sub[features].to_numpy(dtype=float)
    Xd = _np.column_stack([_np.ones(len(X)), X])
    beta, *_ = _np.linalg.lstsq(Xd, Y, rcond=None)
    fitted = Xd @ beta
    resid = Y - fitted
    fig, axes = _plt.subplots(1, 2, figsize=(11, 4.2))
    axes[0].scatter(fitted, resid, s=12, alpha=0.6, color="#3182bd")
    axes[0].axhline(0, color="black", lw=1)
    axes[0].set_xlabel("fitted")
    axes[0].set_ylabel("residual")
    axes[0].set_title(f"Residuals vs fitted (n={len(resid)})")
    try:
        (_osm, _osr, _slope), _ = _stats.probplot(resid, dist="norm", plot=axes[1])
        axes[1].set_title("Normal Q-Q")
    except Exception:
        axes[1].text(0.5, 0.5, "Q-Q unavailable", ha="center", va="center")
    fig.tight_layout()
    data_df = _pd.DataFrame({"fitted": fitted, "residual": resid}) if save_data else None
    return _save_fig(fig, out, data=data_df)


def plot_qq(df, column, out, save_data=True):
    """Normal Q-Q plot for one numeric column."""
    _require("pandas"); _require("scipy"); _require("matplotlib")
    x = _pd.to_numeric(df[column], errors="coerce").dropna().to_numpy(dtype=float)
    if len(x) < 3:
        raise ValueError("Q-Q plot needs >=3 non-missing values")
    fig, ax = _plt.subplots(figsize=(5.5, 5))
    _stats.probplot(x, dist="norm", plot=ax)
    ax.set_title(f"Normal Q-Q: {column} (n={len(x)})")
    data_df = _pd.DataFrame({str(column): x}) if save_data else None
    return _save_fig(fig, out, data=data_df)


def plot_confusion_matrix(metrics, out, save_data=True):
    """Plot and save the confusion matrix from a classifier evaluation result."""
    _require("matplotlib"); _require("numpy")
    labels = [str(l) for l in metrics["labels"]]
    cm = _np.asarray(metrics["confusion_matrix"], dtype=float)
    fig, ax = _plt.subplots(figsize=(max(4.5, len(labels) * 1.1), max(4, len(labels) * 0.9)))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(labels)), labels, rotation=45, ha="right")
    ax.set_yticks(range(len(labels)), labels)
    for i in range(len(labels)):
        for j in range(len(labels)):
            ax.text(j, i, f"{int(cm[i, j])}", ha="center", va="center", color="black")
    ax.set_xlabel("predicted")
    ax.set_ylabel("true")
    ax.set_title(f"Confusion matrix (accuracy={metrics.get('accuracy', 0):.3f}, n={int(cm.sum())})")
    fig.colorbar(im, ax=ax)
    data_df = _pd.DataFrame(cm.astype(int), index=labels, columns=labels) if save_data else None
    return _save_fig(fig, out, data=data_df, data_suffix="_confusion")


def plot_elbow_curve(curve, out, save_data=True):
    """Plot elbow curve from elbow_curve() output (inertia and silhouette vs k)."""
    _require("pandas"); _require("matplotlib")
    ks = [c["k"] for c in curve]
    inertia = [c["inertia"] for c in curve]
    fig, ax = _plt.subplots(figsize=(6.5, 4))
    ax.plot(ks, inertia, marker="o", color="#3182bd")
    ax.set_xlabel("k")
    ax.set_ylabel("inertia")
    ax.set_title("KMeans elbow curve")
    if any(c.get("silhouette") is not None for c in curve):
        ax2 = ax.twinx()
        ax2.plot(ks, [c.get("silhouette") for c in curve], marker="s", color="#e6550d")
        ax2.set_ylabel("silhouette")
    data_df = _pd.DataFrame(curve) if save_data else None
    return _save_fig(fig, out, data=data_df)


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


def validate_result_schema(result):
    """Lightweight structural check of a result.json payload (no external deps)."""
    errors = []
    if not isinstance(result, dict):
        return {"valid": False, "errors": ["result must be a JSON object"]}
    if not result.get("case_id"):
        errors.append("case_id is missing or empty")
    if result.get("status") not in ("success", "partial", "failed", "in_progress"):
        errors.append(f"status must be success/partial/failed/in_progress, got {result.get('status')!r}")
    for key in ("main_results", "evidence", "quality_checks", "uncertainty", "notes"):
        if not isinstance(result.get(key), dict):
            errors.append(f"{key} must be an object/dict, got {type(result.get(key)).__name__}")
    if not isinstance(result.get("changes"), (list, dict)):
        errors.append("changes must be a list or object")
    if "provenance" in result and not isinstance(result["provenance"], dict):
        errors.append("provenance must be an object/dict")
    return {"valid": not errors, "errors": errors}


def build_provenance(input_paths=None, command=None, seeds=None, extra=None):
    """Self-contained provenance: input SHA256, dependency versions, seeds, command."""
    shas = {}
    for p in (input_paths or []):
        try:
            if os.path.isfile(p):
                shas[str(p)] = file_sha256(p)
        except Exception:
            pass
    out = {"datasteps_version": __version__, "input_sha256": shas,
           "dependency_versions": dependency_versions(),
           "random_seeds": list(seeds) if seeds is not None else [],
           "run_command": command}
    if extra:
        out.update(extra)
    return out


def write_result_json(path, *, case_id, status, main_results, evidence=None,
                      quality_checks=None, uncertainty=None, changes=None, notes=None,
                      provenance=None, **output_contract_fields):
    """Write result.json: case_id + status + fixed blocks + any output_contract fields.

    provenance (optional) records input file SHA256s / dependency versions / seeds.
    All numpy/pandas values are converted to plain JSON; NaN/Inf become null so
    the file is strict JSON. Structure is validated by validate_result_schema.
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
    if provenance is not None:
        payload["provenance"] = provenance
    payload.update(output_contract_fields)
    clean = _to_jsonable(payload)
    check = validate_result_schema(clean)
    if not check["valid"]:
        raise ValueError(f"invalid result.json structure: {'; '.join(check['errors'])}")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(clean, f, ensure_ascii=False, indent=2, allow_nan=False)
    return clean


def _fields_from_contract_obj(oc):
    """Normalize an output_contract object into a list of field names."""
    if isinstance(oc, str):
        return contract_fields_from_text(oc)
    if isinstance(oc, dict):
        # wrapper shapes: {"fields": {...}}, {"required_fields": [...]}, {"schema": {...}}
        wrap_keys = {"fields", "required_fields", "required", "schema", "properties", "items"}
        if oc and set(oc.keys()) <= wrap_keys:
            names = []
            for k, v in oc.items():
                if isinstance(v, (dict, list, str)) and k != "schema":
                    names.extend(_fields_from_contract_obj(v))
                elif k == "schema" and isinstance(v, dict):
                    names.extend(_fields_from_contract_obj(v.get("properties", v)))
            if names:
                return names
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
                elif "properties" in item:
                    names.extend(_fields_from_contract_obj(item["properties"]))
        return names
    return []


def contract_fields_from_text(text):
    """Best-effort extraction of output_contract fields from task.md text.

    Looks for (a) a JSON object following the words output_contract / 输出契约 /
    输出要求 (fenced or bare), and (b) bullet items '- field: ...' under a heading
    mentioning the output contract. Returns a deduplicated list (may be empty).
    """
    if not text:
        return []
    candidates = []
    # (a) fenced JSON block after a contract keyword
    for m in re.finditer(
            r"(?:output[_\s-]*contract|输出契约|输出要求|结果契约)[^\n]*\n?\s*```(?:json)?\s*(\{.*?\})\s*```",
            text, flags=re.S | re.I):
        try:
            candidates.extend(_fields_from_contract_obj(json.loads(m.group(1))))
        except Exception:
            pass
    # (a2) bare JSON object right after the keyword
    if not candidates:
        for m in re.finditer(r"(?:output[_\s-]*contract|输出契约|输出要求|结果契约)\s*[:：]?\s*(\{[^\n]*\})",
                             text, flags=re.S | re.I):
            try:
                candidates.extend(_fields_from_contract_obj(json.loads(m.group(1))))
            except Exception:
                pass
    # (b) bullet list under a heading mentioning the contract
    lines = text.splitlines()
    collecting = False
    for ln in lines:
        stripped = ln.strip()
        is_heading = stripped.startswith("#") or (stripped.endswith(":") and len(stripped) < 80
                                                   and not stripped.startswith(("-", "*")))
        if is_heading:
            collecting = bool(re.search(r"output[_\s-]*contract|输出契约|输出要求|结果契约|必需字段",
                                        stripped, flags=re.I))
            continue
        if collecting:
            m = re.match(r"^\s*[-*]\s*`?([^`:：]+?)`?\s*[:：]", ln)
            if m:
                name = m.group(1).strip()
                if name and len(name) <= 60:
                    candidates.append(name)
    seen, out = set(), []
    for c in candidates:
        c = str(c).strip()
        if c and c not in seen:
            seen.add(c); out.append(c)
    return out


def load_case(path):
    """Read a case.json (and sibling task.md when present) and normalize fields.

    Returns dict with: path, raw, case_id, task (text), task_path,
    output_contract (raw), required_fields, contract_source
    ('case_json' | 'task_md' | 'none').
    """
    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"case.json must be an object, got {type(data).__name__}")
    case_id = (data.get("case_id") or data.get("id") or data.get("caseId")
               or os.path.splitext(os.path.basename(path))[0])
    task = data.get("task") or data.get("task_md") or data.get("description") or data.get("prompt")
    # sibling task.md fallback
    base = os.path.dirname(os.path.abspath(path))
    task_path = os.path.join(base, "task.md")
    if (not task) and os.path.exists(task_path):
        try:
            with open(task_path, "r", encoding="utf-8-sig", errors="replace") as f:
                task = f.read()
        except Exception:
            task = None
    oc = (data.get("output_contract") or data.get("outputContract")
          or data.get("output") or data.get("output_requirements") or {})
    fields = _fields_from_contract_obj(oc)
    source = "case_json" if fields else "none"
    if not fields:
        text = task or ""
        # also try sibling task.md even if task text came from case.json
        if os.path.exists(task_path):
            try:
                with open(task_path, "r", encoding="utf-8-sig", errors="replace") as f:
                    text = text + "\n" + f.read()
            except Exception:
                pass
        fields = contract_fields_from_text(text)
        source = "task_md" if fields else "none"
    return {"path": path, "raw": data, "case_id": case_id, "task": task,
            "task_path": task_path if os.path.exists(task_path) else None,
            "output_contract": oc, "required_fields": fields,
            "contract_source": source, "_loaded_case": True}


def output_contract_fields(case):
    """Extract required result field names from a case dict/loaded case/path.

    Handles dict fields, lists of names/dicts, wrapper objects
    ({fields:...}/{required_fields:...}/{schema:{properties:...}}), and a text
    contract (JSON block or bullet list). Returns [] when nothing is found.
    """
    if isinstance(case, str):
        case = load_case(case)
    if isinstance(case, dict) and case.get("_loaded_case"):
        fields = case.get("required_fields") or []
        if fields:
            return list(fields)
        oc = case.get("output_contract")
        fields = _fields_from_contract_obj(oc)
        if fields:
            return fields
        return contract_fields_from_text(case.get("task") or "")
    if isinstance(case, dict):
        oc = (case.get("output_contract") or case.get("outputContract")
              or case.get("output") or case.get("output_requirements") or {})
        fields = _fields_from_contract_obj(oc)
        if fields:
            return fields
        return contract_fields_from_text(str(case.get("task") or case.get("task_md") or ""))
    return []


def check_result_coverage(result, case, allow_empty=False):
    """Verify every output_contract field is present (and non-empty) in result.

    Returns {"coverage": float 0-1, "missing": [...], "empty": [...],
    "case_id_ok": bool, "status_ok": bool, "complete": bool,
    "contract_defined": bool, "required_count": int, "note": str}.
    complete is False when no contract fields could be found, so an empty
    contract can never masquerade as 100% coverage.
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
    defined = n > 0
    note = ""
    if not defined:
        note = ("no output_contract fields found in case.json/task.md; "
                "parse the task manually and verify required fields by hand")
    return {"coverage": coverage, "missing": missing, "empty": empty,
            "case_id_ok": case_id_ok, "status_ok": status_ok,
            "contract_defined": defined, "required_count": n,
            "complete": (defined and not missing and not empty and case_id_ok and status_ok),
            "note": note}


def flatten_results(obj, prefix=""):
    """Flatten nested dict/list results into {dotted.path: scalar_value}."""
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            path = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, (dict, list, tuple)):
                out.update(flatten_results(v, path))
            else:
                out[path] = v
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            path = f"{prefix}[{i}]"
            if isinstance(v, (dict, list, tuple)):
                out.update(flatten_results(v, path))
            else:
                out[path] = v
    else:
        out[prefix] = obj
    return out


def resolve_contract_fields(case, result, scope=None, use_aliases=True):
    """Try to fill output_contract fields from values already present in result.

    Searches scalar leaf values in result["main_results"] (optionally restricted
    to a sub-tree such as scope="auto_summary") plus top-level extra fields by
    exact key name (case-insensitive) or normalized name (ignoring
    underscores/case). A value is auto-filled only when the match is unique (or
    all matching candidates have the same value when not restricted); ambiguous
    matches are reported with candidate paths. Never invents values.

    scope: optional dot path under main_results to restrict the search (e.g.
           "auto_summary"); top-level result fields are ignored in that mode.
    use_aliases: enable safe synonyms (r2 -> r_squared, pval -> p_value, ...).
    Returns {"values": {...}, "matched": {field: {...}}, "ambiguous": {...},
             "missing": [...], "required": [...]}.
    """
    required = output_contract_fields(case)
    fixed = {"case_id", "status", "main_results", "evidence", "quality_checks",
             "uncertainty", "changes", "notes", "provenance"}
    flat = {}
    if isinstance(result, dict):
        if scope:
            node = result.get("main_results", {})
            for part in str(scope).split("."):
                node = node.get(part, {}) if isinstance(node, dict) else {}
            if isinstance(node, (dict, list)):
                flat.update(flatten_results(node, "main_results." + str(scope)))
        else:
            if isinstance(result.get("main_results"), (dict, list)):
                flat.update(flatten_results(result["main_results"], "main_results"))
            for k, v in result.items():
                if k not in fixed and not isinstance(v, (dict, list)):
                    flat[str(k)] = v

    def norm(s):
        return re.sub(r"[^a-z0-9]", "", str(s).lower())

    by_leaf, by_norm = {}, {}
    for path, val in flat.items():
        if isinstance(val, (dict, list)):
            continue
        leaf = re.split(r"\.|\[", path)[-1].rstrip("]")
        by_leaf.setdefault(leaf.lower(), []).append((path, val))
        by_norm.setdefault(norm(leaf), []).append((path, val))

    # safe synonyms: only where both names unambiguously denote the same metric
    aliases = {
        "r2": "r_squared", "rsq": "r_squared", "rsquared": "r_squared",
        "adjr2": "adjusted_r_squared", "adjustedr2": "adjusted_r_squared",
        "adjrsquared": "adjusted_r_squared",
        "pvalue": "p_value", "pval": "p_value",
        "effect": "effect_size", "effectsize": "effect_size",
        "macrof1": "macro_f1", "weightedf1": "weighted_f1",
        "silhouettescore": "silhouette",
        "nclusters": "n_clusters", "bestk": "n_clusters",
    }
    values, matched, ambiguous, missing = {}, {}, {}, []
    for f in required:
        if not scope and f in result and result.get(f) is not None and not isinstance(result.get(f), (dict, list)):
            values[f] = result[f]
            matched[f] = {"path": f, "value": result[f], "method": "top_level"}
            continue
        cands = by_leaf.get(str(f).lower(), []) or by_norm.get(norm(f), [])
        if not cands and use_aliases and norm(f) in aliases:
            cands = by_norm.get(norm(aliases[norm(f)]), [])
        if cands and not scope:
            # prefer explicit auto_summary.* suggestions when present
            preferred = [(p, v) for p, v in cands if ".auto_summary." in p or p.startswith("main_results.auto_summary.")]
            if preferred:
                cands = preferred
        if len(cands) == 1:
            values[f] = cands[0][1]
            matched[f] = {"path": cands[0][0], "value": cands[0][1], "method": "unique_match"}
        elif len(cands) > 1:
            uniq = {json.dumps(_to_jsonable(v), sort_keys=True, ensure_ascii=False) for _, v in cands}
            if len(uniq) == 1 and not scope:
                values[f] = cands[0][1]
                matched[f] = {"paths": [p for p, _ in cands], "value": cands[0][1],
                              "method": "identical_matches"}
            else:
                ambiguous[f] = {"candidates": [{"path": p, "value": _to_jsonable(v)}
                                               for p, v in cands[:6]]}
                missing.append(f)
        else:
            missing.append(f)
    return {"values": values, "matched": matched, "ambiguous": ambiguous,
            "missing": missing, "required": required}


def write_run_log(path, commands, extra=None):
    """Write an execution log with commands, versions, and extra facts.

    `commands` may be strings or dicts with keys cmd, returncode, duration_s,
    stdout, stderr (captured output is truncated to keep the log compact).
    """
    lines = ["# run.log", "", "## dependency versions"]
    for k, v in dependency_versions().items():
        lines.append(f"- {k}: {v}")
    lines += ["", "## commands"]
    for c in commands:
        if isinstance(c, dict):
            cmd = c.get("cmd", "")
            lines.append(f"- `{cmd}`")
            for k in ("returncode", "duration_s"):
                if k in c and c[k] is not None:
                    lines.append(f"  - {k}: {c[k]}")
            for k in ("stdout", "stderr"):
                if c.get(k):
                    txt = str(c[k]).strip().replace("\n", "\n    ")
                    lines.append(f"  - {k}:\n    {txt[:4000]}")
        else:
            lines.append(f"- `{c}`")
    if extra:
        lines += ["", "## extra"]
        for k, v in extra.items():
            lines.append(f"- {k}: {v}")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def append_run_log(path, cmd, returncode=None, duration_s=None, stdout="", stderr=""):
    """Append one executed command (with captured output) to run.log."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"\n### $ {cmd}\n")
        if returncode is not None:
            f.write(f"- returncode: {returncode}\n")
        if duration_s is not None:
            f.write(f"- duration_s: {duration_s}\n")
        if stdout:
            f.write("- stdout:\n```\n" + str(stdout).strip()[:4000] + "\n```\n")
        if stderr:
            f.write("- stderr:\n```\n" + str(stderr).strip()[:2000] + "\n```\n")
    return path


def file_sha256(path):
    """SHA256 hex digest of a file (for evidence/provenance)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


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
        # 10) relative plot filename + sidecar CSV of plotted values
        cwd = os.getcwd()
        try:
            os.chdir(td)
            rel = plot_distribution(g, "v", "rel_fig.png")
            checks["plot_relative_path_and_data_csv"] = (
                os.path.exists(rel) and os.path.exists("rel_fig_data.csv"))
        finally:
            os.chdir(cwd)
        # 11) sentinel detection
        checks["sentinel"] = detect_sentinels(_pd.DataFrame({"x": [-999, 1, 2, 0]})) == {
            "x": {"-999": 1, "0": 1}}
        # 12) winsorize / flag_outliers / filter_rows preserves index
        led2 = CleanLedger(_pd.DataFrame({"v": [1.0, 2.0, 3.0, 100.0]}))
        led2.winsorize("v", lower=0.1, upper=0.9)
        led2.flag_outliers("v", method="zscore", k=1.0)
        idx_before = list(led2.df.index)
        led2.filter_rows(led2.df["v"] > 0, reason="keep positive")
        checks["ledger_winsorize_flag_filter_index"] = (
            "v_outlier" in led2.df.columns and list(led2.df.index) == idx_before)
        # 13) correlation CI + pairwise n
        checks["correlation_ci"] = (
            float(corr["ci95_low"].loc["v", "v2"]) > 0.99
            and float(corr["n_pairs"].loc["v", "v2"]) == len(g))
        # 14) OLS diagnostics
        dfd = _pd.DataFrame({
            "y": [1.1, 1.9, 3.2, 3.8, 5.1, 5.9, 7.2, 7.8, 9.1, 9.9, 11.1, 11.8],
            "x": list(range(1, 13)),
            "z": [2, 1, 4, 3, 6, 5, 8, 7, 10, 9, 12, 11]})
        od = ols(dfd, "y", ["x", "z"])
        checks["ols_diagnostics"] = all(
            k in od["diagnostics"] for k in
            ("durbin_watson", "breusch_pagan_p", "vif", "condition_number"))
        # 15) paired comparison
        pr = compare_paired(_pd.DataFrame({"before": [1, 2, 3, 4, 5, 6, 7, 8],
                                           "after": [2, 3, 4, 5, 6, 7, 8, 10]}),
                            "before", "after")
        checks["compare_paired"] = (pr["p_value"] < 0.05 and pr["n_pairs"] == 8)
        # 16) categorical association
        cat = _pd.DataFrame({"a": ["x"] * 10 + ["y"] * 10,
                             "b": ["u"] * 9 + ["v"] + ["u"] + ["v"] * 9})
        ca = categorical_association(cat, "a", "b")
        checks["categorical_association"] = (ca["p_value"] < 0.01 and ca["cramers_v"] > 0.5)
        # 17) merge report + schema check + input discovery
        ml = merge_with_report(
            _pd.DataFrame({"id": [1, 2, 3], "a": [10, 20, 30]}),
            _pd.DataFrame({"id": [2, 3, 4], "b": [200, 300, 400]}),
            on="id", how="outer")
        sch = check_schema(df, {"grp": "categorical", "num": "numeric", "missing_col": "numeric"})
        disc = discover_inputs(td)
        checks["merge_schema_discover"] = (
            ml["report"]["left_only_keys"] == 1 and ml["report"]["right_only_keys"] == 1
            and len(ml["merged"]) == 4 and sch["missing"] == ["missing_col"]
            and not sch["ok"] and any("sha256" in d for d in disc))
        # 18) classification: kNN, logistic, cross-validation
        rs = _np.random.RandomState(1)
        cl = _pd.DataFrame({"f1": _np.r_[rs.normal(0, 0.5, 25), rs.normal(3, 0.5, 25)],
                            "f2": _np.r_[rs.normal(0, 0.5, 25), rs.normal(2, 0.5, 25)]})
        cl["y"] = ["a"] * 25 + ["b"] * 25
        mk = train_test_evaluate_classifier(cl, "y", ["f1", "f2"], method="knn", k=5)
        mlg = train_test_evaluate_classifier(cl, "y", ["f1", "f2"], method="logistic")
        cv = cross_validate_classifier(cl, "y", ["f1", "f2"], method="knn", folds=5)
        checks["classification"] = (
            mk["accuracy"] > 0.8 and mlg["accuracy"] > 0.8
            and cv["accuracy_mean"] > 0.8 and len(mk["confusion_matrix"]) == 2)
        # 19) kmeans + elbow
        cm = kmeans(cl, ["f1", "f2"], n_clusters=2, n_init=4, random_state=42)
        el = elbow_curve(cl, ["f1", "f2"], k_range=range(2, 4), random_state=42)
        checks["kmeans_elbow"] = (cm["silhouette"] is not None and cm["silhouette"] > 0.5
                                  and len(el) == 2)
        # 20) single-table SQLite returns a DataFrame
        dbp = os.path.join(td, "t.db")
        con = sqlite3.connect(dbp)
        con.execute("create table t(a int, b text)")
        con.execute("insert into t values (1,'x'),(2,'y')")
        con.commit(); con.close()
        dbs, dbm = read_table(dbp)
        checks["sqlite_single_table"] = (
            isinstance(dbs, _pd.DataFrame) and len(dbs) == 2 and dbm.get("table") == "t")
        # 21) contract parsing from task.md text / nested wrappers / empty contract
        checks["contract_text_parse"] = contract_fields_from_text(
            "## Output contract\n- mean_diameter: float\n- p_value: float\n") == \
            ["mean_diameter", "p_value"]
        checks["contract_nested"] = output_contract_fields(
            {"output_contract": {"required_fields": ["r2", "rmse"]}}) == ["r2", "rmse"]
        cc = check_result_coverage({"case_id": "c", "status": "partial"}, {"output_contract": {}})
        checks["contract_empty_not_complete"] = (
            cc["contract_defined"] is False and cc["complete"] is False)
        # 22) run log with captured output + result.json provenance
        rl = os.path.join(td, "run.log")
        write_run_log(rl, [{"cmd": "python x.py", "returncode": 0, "duration_s": 1.2,
                            "stdout": "ok"}], extra={"note": "t"})
        append_run_log(rl, "python y.py", returncode=0, stdout="done")
        txt = open(rl, encoding="utf-8").read()
        checks["run_log_capture"] = (
            "returncode: 0" in txt and "python y.py" in txt and "ok" in txt)
        write_result_json(p, case_id="selftest", status="success", main_results={},
                          provenance={"input_sha256": "abc"})
        checks["result_provenance"] = (
            json.load(open(p, encoding="utf-8"))["provenance"]["input_sha256"] == "abc")
        # 23) residual diagnostics + confusion matrix + Q-Q plots
        rd = plot_residual_diagnostics(dfd, "y", ["x", "z"], os.path.join(td, "resid.png"))
        pcm = plot_confusion_matrix(mk, os.path.join(td, "cm.png"))
        pqq = plot_qq(g, "v", os.path.join(td, "qq.png"))
        checks["extra_plots"] = all(
            os.path.exists(f) for f in (rd, pcm, pqq, rd.replace(".png", "_data.csv")))
        # 24) sqlite_query read-only access + write rejection
        q, qm = sqlite_query(dbp, "SELECT * FROM t ORDER BY a")
        write_blocked = False
        try:
            sqlite_query(dbp, "DELETE FROM t")
        except ValueError:
            write_blocked = True
        checks["sqlite_query"] = (
            len(q) == 2 and qm["n_rows"] == 2 and qm["columns"] == ["a", "b"])
        checks["sqlite_query_readonly_guard"] = write_blocked
        # 25) describe_numeric
        dn = describe_numeric(g, ["v"])
        checks["describe_numeric"] = (
            dn["columns"]["v"]["n"] == len(g) and dn["columns"]["v"]["ci95_low"] is not None)
        # 26) flatten_results + resolve_contract_fields (unique vs ambiguous/missing)
        fresh = {"case_id": "c", "status": "partial", "main_results": {
            "auto_summary": {"accuracy": 0.9, "r_squared": 0.5},
            "tables": {"t": {"p_value": 0.01, "effect_size": 0.4}}},
            "evidence": {}, "quality_checks": {}, "uncertainty": {}, "changes": [], "notes": {}}
        rr = resolve_contract_fields(
            {"output_contract": {"accuracy": "x", "r_squared": "x", "missing_field": "x"}}, fresh)
        checks["resolve_contract_fields"] = (
            rr["values"].get("accuracy") == 0.9 and rr["values"].get("r_squared") == 0.5
            and rr["missing"] == ["missing_field"])
        # 27) JSON table read
        jp = os.path.join(td, "t.json")
        with open(jp, "w", encoding="utf-8") as f:
            json.dump([{"a": 1, "b": "x"}, {"a": 2, "b": "y"}], f)
        jd, jm = read_table(jp)
        checks["read_json_table"] = (jd.shape == (2, 2) and jm["format"] == "json")
        # 28) v1.4 audits: duplicate/missing/outlier reports
        aud = _pd.DataFrame({"id": [1, 1, 2, 3], "val": [10.0, 20.0, 30.0, 100.0],
                             "grp": ["u", "v", "u", "v"]})
        dr = duplicate_report(aud, subset=["id"])
        mr = missing_report(_pd.DataFrame({"a": [1, None, 3], "b": [None, None, "x"],
                                            "grp": ["u", "v", "u"]}), by="grp")
        orp = outlier_report(aud)
        checks["duplicate_report"] = (
            dr["n_duplicate_groups"] == 1 and dr["n_extra_rows_if_keep_first"] == 1
            and dr["conflicting_columns"].get("val") == 1)
        checks["missing_report"] = (
            mr["n_cells_missing"] == 3 and mr["n_complete_rows"] == 1
            and "by_group" in mr and mr["by_group"]["u"]["n"] == 2)
        checks["outlier_report"] = orp["val"]["n_outliers"] >= 1
        # 29) datetime + categorical encoding + units
        dtd, dtr = coerce_datetime(_pd.DataFrame({"d": ["2024-01-01", "bad", None]}), ["d"])
        enc, emap = encode_categorical(_pd.DataFrame({"x": [1, 2, 3], "g": ["a", "b", "a"]}), ["g"])
        u1, um1 = convert_units(_pd.DataFrame({"len": [1.0, 2.0]}), "len", "m", "cm")
        u2, um2 = convert_units(_pd.DataFrame({"t": [0.0, 100.0]}), "t", "C", "F")
        cu = check_units({"a": "cm"}, {"a": "m"})
        checks["coerce_datetime"] = (dtr["d"]["n_invalid"] == 1 and str(dtd["d"].dtype).startswith("datetime"))
        checks["encode_categorical"] = (
            any(str(c).startswith("g=") for c in enc.columns) and emap["levels"]["g"] == ["a", "b"])
        checks["convert_units"] = (
            abs(float(u1["len"].iloc[0]) - 100.0) < 1e-9
            and abs(float(u2["t"].iloc[0]) - 32.0) < 1e-9
            and cu["ok"] is False and abs(um1["factor"] - 100.0) < 1e-9)
        # 30) strict schema + FDR BH + stricter resolver scope
        sstrict = check_schema(
            _pd.DataFrame({"num": [1, 2, 99], "cat": [1, 2, 3]}),
            {"num": {"kind": "numeric", "min": 0, "max": 50},
             "cat": {"kind": "categorical"}},
            units={"num": "cm"}, actual_units={"num": "mm"})
        bh = _adjust_pvalues(_np.array([0.01, 0.04, 0.03]), "fdr_bh")
        scoped = resolve_contract_fields(
            {"output_contract": {"accuracy": "x", "n_rows": "x"}},
            {"case_id": "c", "status": "partial", "main_results": {
                "auto_summary": {"n_rows": 10},
                "tables": {"t": {"accuracy": 0.9, "n_rows": 10}}},
             "evidence": {}, "quality_checks": {}, "uncertainty": {}, "changes": [], "notes": {}},
            scope="auto_summary")
        checks["check_schema_strict"] = (
            sstrict["ok"] is False and any(v["rule"] == "max" for v in sstrict["violations"])
            and any(v["expected"] == "categorical" for v in sstrict["type_mismatches"])
            and len(sstrict["unit_mismatches"]) == 1)
        checks["fdr_bh"] = bool(_np.allclose(bh, [0.03, 0.04, 0.04]))
        checks["resolve_scope"] = (
            scoped["values"].get("n_rows") == 10 and "accuracy" in scoped["missing"])
        # 31) classification AUC/coefficients, cluster profile, PCA
        cp = cluster_profile(cl, [0] * 25 + [1] * 25, ["f1", "f2"])
        pcat = pca_transform(cl, ["f1", "f2"], n_components=2)
        checks["classification_extras"] = (
            mlg.get("roc_auc") is not None and mlg["roc_auc"] > 0.8
            and len(mlg["logistic_coefficients"]["weights"][0]) == 3)
        checks["cluster_profile_pca"] = (
            abs(cp["clusters"]["0"]["features"]["f1"]["mean"]) < 2.0
            and len(pcat["explained_variance_ratio"]) == 2
            and pcat["cumulative_explained"] > 0.8)
        # 32) new plots: time series / ROC / PCA / scatter trend
        ts = _pd.DataFrame({"date": _pd.date_range("2024-01-01", periods=8).astype(str),
                            "v": [1, 2, 3, 2, 4, 5, 4, 6]})
        pts = plot_time_series(ts, "date", "v", os.path.join(td, "ts.png"))
        prc = plot_roc_curve([0, 0, 1, 1], [0.1, 0.3, 0.7, 0.9], os.path.join(td, "roc.png"))
        ppc = plot_pca(cl, ["f1", "f2"], os.path.join(td, "pca.png"), color_by="y")
        psc = plot_scatter(_pd.DataFrame({"x": [1, 2, 3, 4], "y": [2, 4, 5, 8]}),
                           "x", "y", os.path.join(td, "sc.png"))
        checks["new_plots"] = all(os.path.exists(f) for f in (pts, prc["figure"], ppc["figure"], psc)) \
            and prc["auc"] > 0.9
        # 33) schema validation + provenance + PRAGMA assignment rejection
        vr_ok = validate_result_schema({"case_id": "c", "status": "partial", "main_results": {},
                                        "evidence": {}, "quality_checks": {}, "uncertainty": {},
                                        "changes": [], "notes": {}})
        vr_bad = validate_result_schema({"case_id": "", "status": "weird"})
        pv = build_provenance(["/nonexistent"], command="python x.py", seeds=[42])
        pragma_blocked = False
        try:
            sqlite_query(dbp, "PRAGMA journal_mode=WAL")
        except ValueError:
            pragma_blocked = True
        checks["validate_result_schema"] = vr_ok["valid"] and not vr_bad["valid"]
        checks["provenance"] = (
            pv["datasteps_version"] == __version__ and pv["random_seeds"] == [42]
            and "python" in pv["dependency_versions"])
        checks["sqlite_pragma_guard"] = pragma_blocked
        # 34) nested JSON table read
        jn = os.path.join(td, "nested.json")
        with open(jn, "w", encoding="utf-8") as f:
            json.dump({"tables": {"a": [{"x": 1, "y": {"z": 2}}, {"x": 3, "y": {"z": 4}}]}}, f)
        jnd, jnm = read_table(jn)
        checks["read_nested_json"] = (isinstance(jnd, _pd.DataFrame) and len(jnd) == 2
                                      and "y.z" in list(jnd.columns))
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


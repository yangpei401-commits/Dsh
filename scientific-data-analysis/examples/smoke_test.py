#!/usr/bin/env python3
"""smoke_test.py — self-contained regression smoke test for the Skill (no external data).

Runs:
  1. datasteps --selftest (all primitives; currently 49 checks)
  2. auto_analyze --selftest (work-only default, --commit contract, unsupported input)
  3. examples/run_example.py on the synthetic example_case (contract coverage 6/6)
  4. examples/benchmark_demo.py (naive vs Skill synthetic benchmark)

Usage: python examples/smoke_test.py
Outputs are written to a temporary directory under the current working directory
and removed afterwards. For real UCI-data regressions see README (data not shipped).
"""
from __future__ import annotations

import contextlib
import io
import os
import shutil
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
sys.path.insert(0, HERE)
import datasteps as ds  # noqa: E402
import auto_analyze as aa  # noqa: E402
import run_example  # noqa: E402
import benchmark_demo  # noqa: E402


def main():
    td = os.path.join(os.getcwd(), f"skill_smoke_{uuid.uuid4().hex[:8]}")
    os.makedirs(td, exist_ok=True)
    try:
        checks = {}
        checks["datasteps_selftest"] = all(ds.selftest(verbose=False).values())
        checks["auto_analyze_selftest"] = all(aa.selftest().values())
        with contextlib.redirect_stdout(io.StringIO()):
            rc = run_example.main(os.path.join(td, "example"))
        ex_res = os.path.join(td, "example", "result.json")
        checks["example_run"] = (rc == 0 and os.path.exists(ex_res)
                                 and os.path.exists(os.path.join(td, "example", "report.md")))
        with contextlib.redirect_stdout(io.StringIO()):
            bj = benchmark_demo.main(os.path.join(td, "benchmark"))
        checks["benchmark_run"] = os.path.exists(bj)
        for name, ok in checks.items():
            print(f"[{'PASS' if ok else 'FAIL'}] {name}")
        print(f"datasteps checks: {len(ds.selftest(verbose=False))}")
        ok = all(checks.values())
        print("smoke_test:", "PASS" if ok else "FAIL")
        if not ok:
            raise RuntimeError(f"smoke test failed: {[k for k, v in checks.items() if not v]}")
        return checks
    finally:
        shutil.rmtree(td, ignore_errors=True)


if __name__ == "__main__":
    main()

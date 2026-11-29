#!/usr/bin/env python3
"""校验 result.json 是否满足 case.json 的输出契约。

用法: python3 scripts/check_contract.py result.json /input/case.json
通过时退出码 0，否则 1。仅检查结构与状态一致性，不评价内容质量。
"""
import json
import sys

FINAL_STATUSES = {"success", "partial", "cannot_judge", "refused"}


def is_empty(value):
    return value is None or value == "" or value == [] or value == {}


def contract_fields(contract):
    if isinstance(contract, list):
        return [str(x) for x in contract]
    if isinstance(contract, dict):
        required = contract.get("required")
        if isinstance(required, list):
            return [str(x) for x in required]
        properties = contract.get("properties")
        if isinstance(properties, dict):
            return list(properties.keys())
    return []


def check_contract(result, case):
    fields = contract_fields(case.get("output_contract"))
    missing = [f for f in fields if f not in result]
    empty = [f for f in fields if f in result and is_empty(result[f])]
    required_meta = ["status", "sources", "uncertainty", "change_log"]
    missing_meta = [f for f in required_meta if f not in result]
    empty_meta = [f for f in ["sources", "change_log"]
                  if f in result and is_empty(result[f])]
    status = result.get("status")
    status_valid = status in FINAL_STATUSES
    # partial/cannot_judge/refused 允许空字段，但字段仍不得省略；success 不允许契约空字段。
    status_consistent = status_valid and not (
        status == "success" and (missing or empty or missing_meta or empty_meta)
    )
    if "case_id" in case:
        case_id_match = result.get("case_id") == case.get("case_id")
    else:
        case_id_match = "case_id" in result
    passed = bool(case_id_match and not missing and not missing_meta and not empty_meta
                  and status_valid and status_consistent)
    return {
        "status": "passed" if passed else "failed",
        "case_id_match": case_id_match,
        "contract_fields": fields,
        "missing_fields": missing,
        "empty_fields": empty,
        "missing_metadata": missing_meta,
        "empty_metadata": empty_meta,
        "final_status": status,
        "status_valid": status_valid,
        "status_consistent": status_consistent,
        "note": "通过仅表示结构与状态一致，不代表内容质量；空字段在 success 下视为不一致。",
    }


def main():
    if len(sys.argv) != 3:
        print("用法: python3 scripts/check_contract.py result.json case.json", file=sys.stderr)
        sys.exit(2)
    with open(sys.argv[1], encoding="utf-8") as f:
        result = json.load(f)
    with open(sys.argv[2], encoding="utf-8") as f:
        case = json.load(f)
    report = check_contract(result, case)
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    sys.exit(0 if report["status"] == "passed" else 1)


if __name__ == "__main__":
    main()

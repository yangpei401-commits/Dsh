#!/usr/bin/env python3
"""离线自测：用合成文本验证章节识别与锚点校验，不依赖网络或真实论文。

用法: python3 scripts/selftest.py
全部通过时退出码 0；任一失败时退出码 1。合成用例不代表平台正式案例。
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_contract as C  # noqa: E402
import extract_structure as E  # noqa: E402
import verify_anchors as V  # noqa: E402

failures = []


def check(name, condition, detail=""):
    if condition:
        print("PASS", name)
    else:
        failures.append(name)
        print("FAIL", name, detail)


def ids(text):
    return [s["id"] for s in E.build_skeleton(text)]


# 阿拉伯数字与关键词标题
check("arabic+keyword", ids(
    "Abstract\n\nWe study X.\n\n1 Introduction\n\nText.\n\n2 Method\n\nText.\n"
) == ["§abstract", "§1", "§2"])

# 罗马数字
check("roman", ids("I. INTRODUCTION\nText.\nII. METHODS\nText.\n") == ["§I", "§II"])

# 中文枚举与括号编号
check("chinese enum/paren", ids(
    "一、引言\n正文。\n（一）研究背景\n正文。\n二、方法\n正文。\n"
) == ["§一", "§(一)", "§二"])

# 第X章（阿拉伯与中文数字）
check("chinese chapter", ids(
    "第1章 引言\n正文。\n第二章 研究方法\n正文。\n"
) == ["§第1章", "§第二章"])

sk = [{"id": "§1"}]
check("anchor valid", V.validate_anchor_existence("§1 ¶2 p.3", sk, 5, [])["status"] == "passed")
check("multi-anchor", V.validate_anchor_existence(
    "§1 ¶2 p.1; §2 ¶3 p.2", [{"id": "§1"}, {"id": "§2"}], 5, [])["status"] == "passed")
check("anchor without page", V.validate_anchor_existence("§1 ¶2", sk, 5, [])["status"] == "passed")
check("anchor synthesized", V.validate_anchor_existence("synthesized", sk, 5, [])["status"] == "needs_review")
check("anchor missing figure", V.validate_anchor_existence("missing:图2", sk, 5, [])["status"] == "needs_review")
check("section not found", V.validate_anchor_existence("§9 ¶1 p.1", sk, 5, [])["status"] == "failed")
check("page out of range", V.validate_anchor_existence("§1 ¶1 p.99", sk, 5, [])["status"] == "failed")

# quote 中图表编号不应被当成实验数值
r = V.validate_quote_consistency(
    "Table 1 reports 98% accuracy",
    "Table 1 reports 98% accuracy.",
    "准确率 98%",
)
check("figure/table number ignored", r["status"] == "passed", str(r.get("checks")))

# quote 数值与 content 真正不一致时必须失败
r = V.validate_quote_consistency("We achieve 95% accuracy", "We achieve 95% accuracy", "准确率 96%")
check("real numeric mismatch", r["status"] == "failed")

# 无知识点的问答/翻译结果也应正常校验，不能零除崩溃
with tempfile.TemporaryDirectory() as td:
    rp = os.path.join(td, "result.json")
    pp = os.path.join(td, "paper.txt")
    with open(rp, "w", encoding="utf-8") as f:
        json.dump({"case_id": "empty", "paper_card": {}, "knowledge_points": []}, f)
    with open(pp, "w", encoding="utf-8") as f:
        f.write("text")
    proc = subprocess.run([sys.executable, os.path.join(HERE, "verify_anchors.py"), rp, pp],
                          capture_output=True, text=True)
    ok = proc.returncode == 0
    if ok:
        summary = json.loads(proc.stdout)["summary"]
        ok = all(summary[k]["rate"] == "N/A" for k in
                 ["level_1", "level_2", "level_3", "supporting_anchors"])
    check("empty knowledge points", ok, proc.stderr[-300:])

# 契约检查：完整结果通过；缺字段、空值、case_id 不一致和 in_progress 必须失败
case = {"case_id": "c1", "output_contract": ["summary", "anchors"]}
good = {"case_id": "c1", "summary": "有效摘要", "anchors": ["§1 ¶1 p.1"],
        "status": "success", "sources": [{"path": "paper.pdf"}],
        "uncertainty": [], "change_log": [{"step": "final"}]}
r = C.check_contract(good, case)
check("contract valid", r["status"] == "passed", json.dumps(r, ensure_ascii=False))
bad = {"case_id": "c2", "summary": "", "status": "in_progress",
       "sources": [], "uncertainty": [], "change_log": []}
r = C.check_contract(bad, case)
check("contract failures detected",
      r["status"] == "failed" and r["missing_fields"] == ["anchors"]
      and r["empty_fields"] == ["summary"] and not r["case_id_match"]
      and not r["status_valid"] and not r["status_consistent"]
      and r["empty_metadata"] == ["sources", "change_log"],
      json.dumps(r, ensure_ascii=False))
partial = dict(good, summary="", status="partial")
r = C.check_contract(partial, case)
check("contract partial empty allowed",
      r["status"] == "passed" and r["empty_fields"] == ["summary"]
      and r["status_consistent"], json.dumps(r, ensure_ascii=False))
not_applicable = dict(good, summary="不适用：纯翻译任务")
r = C.check_contract(not_applicable, case)
check("contract not-applicable accepted", r["status"] == "passed",
      json.dumps(r, ensure_ascii=False))

print("\n%d checks failed" % len(failures))
sys.exit(1 if failures else 0)

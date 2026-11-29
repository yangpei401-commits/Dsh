#!/usr/bin/env python3
"""离线自测：用合成文本验证章节识别与锚点校验，不依赖网络或真实论文。

用法: python3 scripts/selftest.py
全部通过时退出码 0；任一失败时退出码 1。合成用例不代表平台正式案例。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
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

print("\n%d checks failed" % len(failures))
sys.exit(1 if failures else 0)

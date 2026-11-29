#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
prepare_case.py — 文献翻译案例准备（抽取原文 → 语义分段 → 生成工作文件）。

把「读材料」与「分段」这两步从 Agent 的自由发挥变成确定性步骤：

    输入目录（默认 /input）
        case.json        —— 含 case_id（及可选 output_contract / 语言 / 材料路径）
        task.md          —— 任务说明（可选）
        *.pdf / *.txt / *.md —— 待翻译原文（PDF 用 pdftotext -layout 抽取）

    输出目录（默认 /app/work）
        case_meta.json   —— 案例元信息（case_id、语言、原文路径、output_contract）
        segments.json    —— 逐段源文 + 空译文槽（Agent 只需填 translation 等字段）
        term_table.json  —— 术语表骨架（Agent 按 term_table_template.md 填写）

用法：
    python3 prepare_case.py [--input-dir /input] [--work-dir /app/work]
    python3 prepare_case.py --text paper.txt --case-id demo --work-dir work

退出码：0 成功；2 找不到原文或解析失败（并在 stderr 说明）。
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys


def find_material(input_dir: str, case: dict, explicit: str = None):
    """定位待翻译原文；返回 (path, kind)，kind ∈ {pdf, text}。"""
    if explicit:
        return explicit, ("pdf" if explicit.lower().endswith(".pdf") else "text")

    # 1) case.json 显式字段
    for key in ("material", "pdf", "source_file", "source_path", "input_file"):
        v = case.get(key)
        if isinstance(v, str) and v:
            p = v if os.path.isabs(v) else os.path.join(input_dir, v)
            if os.path.exists(p):
                return p, ("pdf" if p.lower().endswith(".pdf") else "text")

    # 2) 目录内候选（排除 case.json / task.md）
    cands = []
    for pat in ("*.pdf", "*.txt", "*.md"):
        cands += glob.glob(os.path.join(input_dir, pat))
    cands = [c for c in cands
             if os.path.basename(c).lower() not in ("case.json", "task.md")]
    if not cands:
        return None, None
    # 优先 pdf，其次按体积取最大（通常是正文）
    cands.sort(key=lambda p: (0 if p.lower().endswith(".pdf") else 1,
                              -os.path.getsize(p)))
    p = cands[0]
    return p, ("pdf" if p.lower().endswith(".pdf") else "text")


def extract_text(path: str, kind: str) -> str:
    if kind == "pdf":
        try:
            out = subprocess.run(
                ["pdftotext", "-layout", "-enc", "UTF-8", path, "-"],
                capture_output=True, text=True, timeout=120, check=True)
            return out.stdout
        except FileNotFoundError:
            raise RuntimeError("未找到 pdftotext；请安装 poppler-utils，或改用 --text 传入纯文本")
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"pdftotext 解析失败：{e.stderr[:300]}")
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def segment(text: str):
    """按空行切段（单换行视为折行，不切段）；识别标题式段落。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]

    segs, para_no = [], 0
    for b in blocks:
        first = b.splitlines()[0].strip()
        # 标题式：单行、较短、无句末标点、或 Markdown/编号标题
        is_heading = (
            len(b.splitlines()) == 1
            and len(first) <= 80
            and not re.search(r"[。．.！!？?：:；;，,]$", first)
            and (first.startswith("#")
                 or bool(re.match(r"^\d+(?:\.\d+)*\.?\s+\S", first))
                 or bool(re.match(r"^(Abstract|Introduction|Methods?|Results?|Discussion|Conclusions?|"
                                  r"References|摘要|引言|方法|结果|讨论|结论|参考文献)\b", first, re.I)))
        )
        para_no += 1
        segs.append({
            "para_id": f"P{para_no}",
            "kind": "heading" if is_heading else "paragraph",
            "source_text": b,
            "locator": {"page": None, "paragraph": para_no, "span": None},
            "cross": "none",
            "translation": "",
            "confidence": "pending",
            "basis": "",
            "uncertain_items": [],
        })
    return segs


def main():
    ap = argparse.ArgumentParser(description="文献翻译案例准备：抽取 + 分段")
    ap.add_argument("--input-dir", default="/input")
    ap.add_argument("--work-dir", default="/app/work")
    ap.add_argument("--text", default=None, help="直接指定原文文本/PDF 路径")
    ap.add_argument("--case-id", default=None)
    args = ap.parse_args()

    case = {}
    case_path = os.path.join(args.input_dir, "case.json")
    if os.path.exists(case_path):
        try:
            case = json.load(open(case_path, encoding="utf-8"))
        except Exception as e:
            print(f"[warn] case.json 解析失败：{e}", file=sys.stderr)

    task_text = ""
    task_path = os.path.join(args.input_dir, "task.md")
    if os.path.exists(task_path):
        task_text = open(task_path, encoding="utf-8", errors="replace").read()

    path, kind = find_material(args.input_dir, case, args.text)
    if not path:
        print("[error] 未找到待翻译原文（*.pdf / *.txt / *.md）。", file=sys.stderr)
        return 2

    try:
        raw = extract_text(path, kind)
    except RuntimeError as e:
        print(f"[error] {e}", file=sys.stderr)
        return 2

    if not raw.strip():
        print("[error] 抽取结果为空：可能是扫描件（需 OCR）或加密 PDF。", file=sys.stderr)
        return 2

    segs = segment(raw)

    os.makedirs(args.work_dir, exist_ok=True)
    case_id = args.case_id or case.get("case_id") or case.get("id") or "unknown"

    meta = {
        "case_id": case_id,
        "source_language": case.get("source_language", "en"),
        "target_language": case.get("target_language", "zh"),
        "source_path": os.path.abspath(path),
        "source_kind": kind,
        "source_chars": len(raw),
        "segment_count": len(segs),
        "output_contract": case.get("output_contract"),
        "task_instructions": task_text[:4000],
    }
    json.dump(meta, open(os.path.join(args.work_dir, "case_meta.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    json.dump(segs, open(os.path.join(args.work_dir, "segments.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    term_path = os.path.join(args.work_dir, "term_table.json")
    if not os.path.exists(term_path):
        json.dump([], open(term_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    print(json.dumps({
        "status": "ok",
        "case_id": case_id,
        "source_path": meta["source_path"],
        "source_chars": len(raw),
        "segments": len(segs),
        "headings": sum(1 for s in segs if s["kind"] == "heading"),
        "work_dir": os.path.abspath(args.work_dir),
        "next": "填写 segments.json 的 translation/confidence/basis，再运行 assemble_result.py",
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

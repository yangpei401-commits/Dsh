#!/usr/bin/env python3
"""从已抽取的论文纯文本中识别章节骨架与段落/页码边界。

用法:
    python3 extract_structure.py input.txt > skeleton.json
    cat paper.txt | python3 extract_structure.py - > skeleton.json

输入为 PDF 已抽取的纯文本（用 \f 表示换页符）。输出为 section_skeleton JSON，
供 SKILL.md 第 1 步使用。本脚本只做结构切分，不做语义理解。

处理两类标题形态:
  1. 同一行: "3.1 Encoder and Decoder Stacks"
  2. 分离行: 编号单独成行（如 "3.1"），标题在下一行（pdftotext 常见）
以及无编号关键词标题（Abstract / Introduction / 结论 / 参考文献 等）。
"""
import json
import re
import sys

KEYWORD_TITLES = [
    "Abstract", "Introduction", "Related Work", "Background", "Preliminaries",
    "Method", "Methods", "Materials and Methods", "Materials",
    "Experiments", "Experiment", "Results", "Results and Discussion",
    "Discussion", "Conclusion", "Conclusions", "Future Work", "References",
    "Appendix", "Supplementary", "Acknowledgments", "Acknowledgements",
    "摘要", "引言", "绪论", "相关工作", "背景", "方法", "材料与方法", "实验",
    "结果", "结果与讨论", "讨论", "结论", "展望", "参考文献", "附录", "致谢",
]
KEYWORD_SET = {k.lower() for k in KEYWORD_TITLES}

NUMBER_ONLY = re.compile(r'^\s*(\d+(?:\.\d+)*)\s*$')
NUMBER_TITLE = re.compile(r'^\s*(\d+(?:\.\d+)*)\s+([A-Za-z\u00c0-\u024f\u4e00-\u9fff][^\n]*)$')
APPENDIX_TITLE = re.compile(r'^\s*Appendix\s+([A-Z])\s*.*$', re.IGNORECASE)


def is_title_line(line: str) -> bool:
    """判断一行是否像标题：短、含字母/汉字、非纯数字或引用/图注/数学式。"""
    s = line.strip()
    if not s or len(s) > 80:
        return False
    if not re.search(r'[A-Za-z\u4e00-\u9fff]', s):
        return False
    # 排除引用行、图注表注、作者年份、纯数学式
    if re.match(r'^\[\d', s):
        return False
    if re.match(r'^(Figure|Table|Fig\.|Tab\.)\s', s, re.IGNORECASE):
        return False
    if re.search(r'\[\d', s) or re.search(r'\bet al\b', s, re.IGNORECASE) or re.search(r'\(\d{4}\)', s):
        return False
    # 至少含一个 2 字符以上的普通词（排除纯符号/公式）
    if not re.search(r'[A-Za-z\u4e00-\u9fff]{2,}', s):
        return False
    if re.match(r'^[a-z]', s):
        return False
    return True


def level_of_num(num: str) -> int:
    return num.count('.') + 1


def build_skeleton(text: str):
    # 按 \f 切页
    if '\f' in text:
        pages = text.split('\f')
    else:
        pages = [text]

    # 先逐行扫描，把分离的"编号行 + 标题行"合并为完整标题
    lines = []  # (page_no, line)
    for i, pg in enumerate(pages, start=1):
        for ln in pg.split('\n'):
            lines.append((i, ln))

    merged = []  # (page_no, text)
    i = 0
    n = len(lines)
    while i < n:
        page, ln = lines[i]
        m = NUMBER_ONLY.match(ln)
        if m:
            # 找下一个非空行
            j = i + 1
            while j < n and not lines[j][1].strip():
                j += 1
            if j < n and is_title_line(lines[j][1]):
                num = m.group(1)
                title = lines[j][1].strip()
                merged.append((lines[j][0], f"{num} {title}"))
                i = j + 1
                continue
        merged.append((page, ln))
        i += 1

    skeleton = []
    seen = set()
    num_seen = set()  # 已出现的章节编号，用于过滤表格/数据里的伪编号
    for page, ln in merged:
        s = ln.strip()
        if not s:
            continue
        # 1) 同行的编号标题
        m = NUMBER_TITLE.match(s)
        if m and is_title_line(s):
            num = m.group(1)
            parts = num.split('.')
            # 父子层级校验：多级编号的父编号必须已出现，否则视为表格/数据伪标题
            if len(parts) >= 2:
                parent = '.'.join(parts[:-1])
                if parent not in num_seen:
                    continue
            key = s
            skeleton.append({
                "id": "§" + num,
                "title": s,
                "level": level_of_num(num),
                "page_start": str(page),
                "role": "", "follows_from": "", "extraction_basis": "heading",
            })
            num_seen.add(num)
            seen.add(key)
            continue
        # 2) 关键词标题（无编号）
        if is_title_line(s):
            head_word = re.split(r'[\s:：]', s, 1)[0]
            if head_word.lower() in KEYWORD_SET:
                key = s
                skeleton.append({
                    "id": "§" + head_word.lower(),
                    "title": s,
                    "level": 1,
                    "page_start": str(page),
                    "role": "", "follows_from": "", "extraction_basis": "heading",
                })
                seen.add(key)
                continue
            # 3) Appendix X
            if APPENDIX_TITLE.match(s):
                m2 = APPENDIX_TITLE.match(s)
                skeleton.append({
                    "id": "§App." + m2.group(1).upper(),
                    "title": s,
                    "level": 1,
                    "page_start": str(page),
                    "role": "", "follows_from": "", "extraction_basis": "heading",
                })
                continue
    return skeleton


def main():
    if len(sys.argv) > 1 and sys.argv[1] not in ("-", "--help", "-h"):
        with open(sys.argv[1], encoding="utf-8") as f:
            text = f.read()
    else:
        text = sys.stdin.read()
    skeleton = build_skeleton(text)
    json.dump(skeleton, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()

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
# 罗马数字章节：I. INTRODUCTION / II. OBSERVATION / IV. DETECTOR VALIDATION
ROMAN_TITLE = re.compile(
    r'^\s*(I|II|III|IV|V|VI|VII|VIII|IX|X|XI|XII)\.\s+([A-Z][A-Za-z0-9 ,\-–‐:()]{2,})$')
# 中文编号章节：第2章 方法 / 第三章 结果 / 一、引言 / （一）研究背景
_CN_NUM = '一二三四五六七八九十百千零〇两'
CHAPTER_TITLE = re.compile(r'^\s*第\s*([0-9]+|[' + _CN_NUM + r']+)\s*([章节篇部])\s*[、.．:：]?\s*(\S.*)$')
CN_ENUM_TITLE = re.compile(r'^\s*([' + _CN_NUM + r']+)\s*[、．.]\s*(\S.*)$')
CN_PAREN_TITLE = re.compile(r'^\s*[（(]\s*([0-9]+|[' + _CN_NUM + r']+)\s*[）)]\s*(\S.*)$')
_MONTHS = ('JANUARY|FEBRUARY|MARCH|APRIL|MAY|JUNE|JULY|AUGUST|SEPTEMBER|OCTOBER|NOVEMBER|DECEMBER')
# 期刊页眉/日期页眉（噪声）
HEADER_RE = re.compile(
    r'^(PHYSICAL REVIEW|NATURE|SCIENCE|CELL|JOURNAL OF|PROCEEDINGS OF|IEEE|arXiv:)' 
    r'|^\d{1,2}\s+(' + _MONTHS + r')\s+\d{4}$'
    r'|^(week ending|VOL\.|NO\.)\b', re.IGNORECASE)
# 作者单位行（噪声）：含机构/国家关键词
_AFFIL_KW = ('University', 'Institute', 'College', 'Observatory', 'Department',
             'Laboratori', 'Laboratory', 'Centre', 'Center', 'INFN', 'CNRS',
             'Physics', 'Via ', 'Street', 'Avenue', 'Road', 'Universit')
_COUNTRY_KW = ('USA', 'Italy', 'Germany', 'China', 'Japan', 'Korea', 'India',
               'Russia', 'France', 'Kingdom', 'Netherlands', 'Spain', 'Belgium',
               'Poland', 'Hungary', 'Australia', 'Canada', 'Brazil', 'Taiwan',
               'Mexico', 'Switzerland', 'Sweden', 'Norway', 'Finland', 'Austria',
               'Greece', 'Israel', 'Iran', 'Turkey', 'Romania', 'Bulgaria',
               'Czech', 'Slovak', 'Ukraine', 'Singapore', 'Malaysia', 'Thailand')


def is_noise(line: str) -> bool:
    """识别页眉/日期/作者单位等非标题行。"""
    s = line.strip()
    if not s:
        return True
    if HEADER_RE.match(s):
        return True
    # 单位行：以"编号+空格"开头，且含机构或国家关键词
    if re.match(r'^\d+\s', s) and (any(k in s for k in _AFFIL_KW) or any(c in s for c in _COUNTRY_KW)):
        return True
    if any(k in s for k in _AFFIL_KW) and any(c in s for c in _COUNTRY_KW):
        return True
    return False


_FUNC_WORDS = {'a', 'an', 'the', 'of', 'for', 'and', 'or', 'in', 'on', 'to', 'with',
               'by', 'at', 'from', 'as', 'is', 'are', 'was', 'were', 'via', 'into',
               'under', 'over', 'toward', 'towards', 'per', 'vs'}


def _strip_num(s: str) -> str:
    """去掉标题前缀编号（如 '3.1 Encoder...' -> 'Encoder...'）。"""
    return re.sub(r'^\s*\d+(?:\.\d+)*\s+', '', s)


def looks_like_heading_text(s: str) -> bool:
    """编号标题的轻量判定：短、不以句末标点结尾（编号本身已是强信号）。"""
    if re.search(r'[\u4e00-\u9fff]', s):
        # 中文标题：短且不含完整句读
        return 0 < len(s) <= 40 and not re.search(r'[。；，,;.:：]$', s) and '。' not in s
    ws = s.split()
    if not ws or len(ws) > 12:
        return False
    if s.endswith((',', ';', '.')):
        return False
    return True


def looks_like_heading(s: str) -> bool:
    """判断一行是否"像标题文本"（而非完整句子）：全大写，或多数词首字母大写且不以标点结尾。"""
    ws = s.split()
    if not ws or len(ws) > 12:
        return False
    if s.endswith((',', ';', '.', ':')):
        return False
    if re.search(r'[\u4e00-\u9fff]', s):
        # 中文无大小写：短且无完整句读即视为候选标题
        return len(s) <= 40 and '。' not in s and not re.search(r'[；，,;]$', s)
    if s.isupper():
        return True
    if len(ws) == 1:
        # 单词标题：首字母大写且含至少两个字母（Abstract/Results/Conclusion）
        w = ws[0]
        return w[:1].isupper() and sum(c.isalpha() for c in w) >= 2
    caps = sum(1 for w in ws if w[:1].isupper())
    return caps >= 2 and caps / len(ws) >= 0.6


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


def match_cn_heading(s: str):
    """匹配中文编号标题，返回 (id, level, 标题文本)；未命中返回 None。"""
    m = CHAPTER_TITLE.match(s)
    if m:
        return ("§第" + m.group(1) + m.group(2), 1, m.group(3))
    m = CN_PAREN_TITLE.match(s)
    if m:
        return ("§(" + m.group(1) + ")", 2, m.group(2))
    m = CN_ENUM_TITLE.match(s)
    if m:
        return ("§" + m.group(1), 1, m.group(2))
    return None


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
        if m and not is_noise(ln):
            # 找下一个非空行
            j = i + 1
            while j < n and not lines[j][1].strip():
                j += 1
            if j < n and is_title_line(lines[j][1]) and not is_noise(lines[j][1]):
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
        if not s or is_noise(s):
            continue
        # 0) 罗马数字章节（I. INTRODUCTION）
        mr = ROMAN_TITLE.match(s)
        if mr and is_title_line(s) and looks_like_heading(mr.group(2)):
            roman = mr.group(1)
            skeleton.append({
                "id": "§" + roman,
                "title": s,
                "level": 1,
                "page_start": str(page),
                "role": "", "follows_from": "", "extraction_basis": "heading",
            })
            continue
        # 0b) 中文编号章节（第X章 / 一、 / （一））
        cn = match_cn_heading(s)
        if cn and is_title_line(s) and looks_like_heading_text(cn[2]):
            skeleton.append({
                "id": cn[0],
                "title": s,
                "level": cn[1],
                "page_start": str(page),
                "role": "", "follows_from": "", "extraction_basis": "heading",
            })
            continue
        # 1) 同行的编号标题
        m = NUMBER_TITLE.match(s)
        if m and is_title_line(s) and looks_like_heading_text(_strip_num(s)):
            num = m.group(1)
            parts = num.split('.')
            # 单级编号须为小整数（章节号很少 > 30），否则视为数据行
            if len(parts) == 1 and int(num) > 30:
                continue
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
        if is_title_line(s) and looks_like_heading(s):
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
    if "--help" in sys.argv or "-h" in sys.argv:
        print(
            "用法: python3 extract_structure.py <论文文本文件>\n"
            "  从 pdftotext 抽取的文本中提取章节骨架，支持：\n"
            "    阿拉伯数字 (1 / 3.1)、罗马数字 (I. / II.)、中文编号 (第2章 / 一、 / （一）)、\n"
            "    关键词标题 (Abstract / Conclusion / 摘要 / 结论)。\n"
            "  过滤页眉、日期行、作者单位行等噪声；输出章节骨架 JSON 到 stdout。\n"
            "示例: pdftotext paper.pdf paper.txt && python3 extract_structure.py paper.txt > skeleton.json\n"
            "  无参数时从 stdin 读取。"
        )
        return
    if len(sys.argv) > 1 and sys.argv[1] != "-":
        with open(sys.argv[1], encoding="utf-8") as f:
            text = f.read()
    else:
        text = sys.stdin.read()
    skeleton = build_skeleton(text)
    json.dump(skeleton, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""锚点三级校验工具（可独立运行）。

用法:
    python3 verify_anchors.py result.json paper.txt > verification_report.json

输入:
    result.json: 结构化笔记结果（含 paper_card、knowledge_points、anchors）
    paper.txt:   论文原文（pdftotext 抽取，含 \f 换页符）

输出:
    verification_report.json: 三级校验报告

校验级别:
    Level 1: 存在性校验（格式/章节/页码/图表）
    Level 2: 内容一致性校验（quote 精确/模糊/数值匹配）
    Level 3: 语义相关性校验（关键词覆盖，需人工复核）
"""
import json
import re
import sys
import unicodedata
from difflib import SequenceMatcher


def levenshtein(s1, s2):
    """计算编辑距离"""
    if len(s1) < len(s2):
        return levenshtein(s2, s1)
    if len(s2) == 0:
        return len(s1)
    prev = range(len(s2) + 1)
    for i, c1 in enumerate(s1):
        curr = [i + 1]
        for j, c2 in enumerate(s2):
            curr.append(min(prev[j+1] + 1, curr[j] + 1, prev[j] + (c1 != c2)))
        prev = curr
    return prev[-1]


def normalize(s):
    """归一化：NFKC（上下标/全角统一）后去空白与标点、小写"""
    s = unicodedata.normalize('NFKC', s)
    return re.sub(r'[\s\W]', '', s.lower())


def extract_numbers(s):
    """提取数值（NFKC 归一化，处理上下标；剔除图表/公式编号，避免把 Table 1 的 1 当实验数值）"""
    s = unicodedata.normalize('NFKC', s)
    s = re.sub(r'(?i)(?:table|figure|fig\.?|tab\.?|表|图|式)\s*\(?\d+(?:\.\d+)*\)?', '', s)
    return re.findall(r'\d+\.?\d*', s)


def validate_anchor_existence(anchor, section_skeleton, total_pages, figure_table_index):
    """Level 1: 存在性校验（支持多锚点，用分号分隔）"""
    result = {"anchor": anchor, "level": 1, "checks": {}}
    
    # 多锚点拆分
    anchors = [a.strip() for a in anchor.split(';')]
    
    all_valid = True
    for single_anchor in anchors:
        # 特殊锚点：跨章综合（synthesized）/ 图表缺失（missing:图N），
        # 是"需人工复核"标记，不是格式错误，判 needs_review
        if single_anchor == "synthesized" or single_anchor.startswith("missing:"):
            result["checks"]["special"] = f"special_anchor: {single_anchor}"
            result["status"] = "needs_review"
            return result
        # 1. 格式校验
        patterns = [
            r'§[\d.]+ ¶\d+ p\.\d+',      # §2.3 ¶2 p.7
            r'§[\d.]+ p\.\d+',            # §2.3 p.7（无段落号）
            r'图\d+ p\.\d+',              # 图3 p.9
            r'表\d+ p\.\d+',              # 表2 p.8
            r'式\(\d+\) p\.\d+',          # 式(5) p.6
            r'§App\.[A-Z] ¶\d+ p\.\d+',  # §App.A ¶1 p.12
            r'§[A-Za-z]+ ¶\d+ p\.\d+',   # §Abstract ¶1 p.1（允许大写）
            r'§[A-Za-z]+ p\.\d+',         # §Abstract p.1（无段落号）
            r'§[\u4e00-\u9fff]+ ¶\d+ p\.\d+',  # §摘要 ¶1 p.1（CJK）
            r'(摘要|概要|ABSTRACT|Abstract) ¶\d+ p\.\d+',  # 摘要 ¶1 p.1（无§关键词）
            # 无页码形式（预印本/纯文本，anchor-format.md 允许页码置空）
            r'§[\d.]+ ¶\d+$',            # §2.3 ¶2（无页码）
            r'§[A-Za-z]+ ¶\d+$',          # §Methods ¶3（无页码）
            r'§[\u4e00-\u9fff]+ ¶\d+$',    # §摘要 ¶1（无页码）
            r'图\d+$', r'表\d+$', r'式\(\d+\)$',  # 图/表/式（无页码）
        ]
        
        if not any(re.match(p, single_anchor) for p in patterns):
            result["checks"]["format"] = f"invalid_format: {single_anchor}"
            all_valid = False
            continue
        
        # 2. 章节存在性（大小写不敏感）
        section_match = re.search(r'§([\d.]+|App\.[A-Z]|[A-Za-z]+)', single_anchor)
        if section_match:
            section_id = "§" + section_match.group(1)
            skeleton_ids = [s['id'].lower() for s in section_skeleton]
            if section_id.lower() not in skeleton_ids:
                result["checks"]["section"] = f"section_not_found: {section_id}"
                all_valid = False
                continue
        
        # 3. 页码有效性
        page_match = re.search(r'p\.(\d+)', single_anchor)
        if page_match:
            page = int(page_match.group(1))
            if page < 1 or page > total_pages:
                result["checks"]["page"] = f"page_out_of_range: {page}"
                all_valid = False
                continue
        
        # 4. 图表存在性
        fig_match = re.search(r'[图表](\d+)', single_anchor)
        if fig_match:
            fig_id = fig_match.group(0)
            if fig_id not in [f['id'] for f in figure_table_index]:
                result["checks"]["figure"] = f"figure_not_found: {fig_id}"
                all_valid = False
                continue
    
    result["status"] = "passed" if all_valid else "failed"
    if all_valid:
        result["checks"]["all"] = "valid"
    return result


def validate_quote_consistency(quote, anchor_text, content):
    """Level 2: 内容一致性校验"""
    result = {"level": 2, "checks": {}}
    
    # 1. 精确匹配
    if quote in anchor_text:
        # 数值一致性：要求 quote 中的数值均在 content 中出现（content 可含额外汇总数值）
        quote_nums = set(extract_numbers(quote))
        content_nums = set(extract_numbers(content))
        if not quote_nums.issubset(content_nums):
            result["checks"]["numbers"] = f"number_mismatch: {sorted(quote_nums - content_nums)}"
            result["status"] = "failed"
            return result
        result["checks"]["exact_match"] = "quote_verified"
        result["checks"]["numbers"] = "consistent"
        result["status"] = "passed"
        return result
    
    # 2. 模糊匹配（OCR/排版误差容错）
    norm_quote = normalize(quote)
    norm_text = normalize(anchor_text)
    
    if norm_quote in norm_text:
        result["checks"]["fuzzy_match"] = "quote_verified_fuzzy"
        result["status"] = "passed"
        return result
    
    # 3. 编辑距离校验
    threshold = 3 if len(quote) < 50 else int(len(quote) * 0.05)
    
    # 滑动窗口搜索最佳匹配
    best_dist = float('inf')
    for i in range(len(anchor_text) - len(quote) + 1):
        window = anchor_text[i:i+len(quote)]
        dist = levenshtein(quote, window)
        best_dist = min(best_dist, dist)
    
    if best_dist <= threshold:
        result["checks"]["edit_distance"] = f"quote_verified_fuzzy (dist={best_dist})"
        result["status"] = "passed"
        return result
    
    result["checks"]["match"] = "quote_not_found"
    result["status"] = "failed"
    return result


def validate_semantic_relevance(content, anchor_text):
    """Level 3: 语义相关性校验（关键词覆盖）"""
    result = {"level": 3, "checks": {}}
    
    # 提取核心关键词（名词、动词，长度≥2）
    keywords = re.findall(r'[A-Za-z\u4e00-\u9fff]{2,}', content)
    # 过滤停用词
    stopwords = {"the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with", "by"}
    keywords = [k for k in keywords if k.lower() not in stopwords]

    # 中文笔记对英文原文：关键词跨语言无法直接覆盖，转人工语义复核
    if re.search(r'[\u4e00-\u9fff]', content) and not re.search(r'[\u4e00-\u9fff]', anchor_text):
        result["checks"]["cross_language"] = "cjk_notes_on_foreign_text"
        result["status"] = "needs_review"
        return result
    
    if not keywords:
        result["checks"]["keywords"] = "no_keywords"
        result["status"] = "needs_review"
        return result
    
    # 检查关键词覆盖率
    covered = sum(1 for k in keywords if k in anchor_text)
    coverage = covered / len(keywords)
    
    result["checks"]["keyword_coverage"] = f"{coverage:.2%}"
    
    if coverage >= 0.6:
        result["status"] = "passed"
    elif coverage >= 0.3:
        result["status"] = "needs_review"
    else:
        result["status"] = "failed"
    
    return result


def get_anchor_text(anchor, paper_text, section_skeleton):
    """根据锚点获取原文文本"""
    # 简化实现：按页码提取
    page_match = re.search(r'p\.(\d+)', anchor)
    if not page_match:
        return ""
    
    page = int(page_match.group(1))
    pages = paper_text.split('\f')
    
    if page < 1 or page > len(pages):
        return ""
    
    return pages[page - 1]


def main():
    if "--help" in sys.argv or "-h" in sys.argv:
        print(
            "用法: python3 verify_anchors.py <result.json> <论文文本文件>\n"
            "  对 result.json 中 knowledge_points[] 的锚点做三级校验：\n"
            "    L1 存在性（格式/章节/页码/图表）；L2 一致性（quote 精确·模糊·数值子集）；\n"
            "    L3 语义相关性（关键词覆盖；中文笔记对英文原文自动转 needs_review）。\n"
            "  输出校验报告 JSON 到 stdout。"
        )
        return
    if len(sys.argv) < 3:
        print("Usage: python3 verify_anchors.py result.json paper.txt", file=sys.stderr)
        sys.exit(1)
    
    result_path = sys.argv[1]
    paper_path = sys.argv[2]
    
    with open(result_path, encoding='utf-8') as f:
        result = json.load(f)
    
    with open(paper_path, encoding='utf-8') as f:
        paper_text = f.read()
    
    section_skeleton = result.get('paper_card', {}).get('section_skeleton', [])
    figure_table_index = result.get('paper_card', {}).get('figure_table_index', [])
    knowledge_points = result.get('knowledge_points', [])
    
    total_pages = len(paper_text.split('\f'))
    
    report = {
        "case_id": result.get('case_id'),
        "total_knowledge_points": len(knowledge_points),
        "level_1_results": [],
        "level_2_results": [],
        "level_3_results": [],
        "supporting_anchor_results": [],
        "summary": {}
    }
    
    # 三级校验
    for kp in knowledge_points:
        anchor = kp.get('anchor', '')
        quote = kp.get('quote', '')
        content = kp.get('content', '')
        
        # Level 1: 存在性
        l1 = validate_anchor_existence(anchor, section_skeleton, total_pages, figure_table_index)
        l1["kp_id"] = kp.get('id')
        report["level_1_results"].append(l1)

        # 跨章节综合结论的源锚点：逐个做 L1 校验
        for sa in kp.get('supporting_anchors') or []:
            sr = validate_anchor_existence(sa, section_skeleton, total_pages, figure_table_index)
            sr["kp_id"] = kp.get('id')
            sr["supporting_anchor"] = sa
            report["supporting_anchor_results"].append(sr)
        
        # Level 2: 一致性（仅当有 quote）
        if quote:
            anchor_text = get_anchor_text(anchor, paper_text, section_skeleton)
            l2 = validate_quote_consistency(quote, anchor_text, content)
            l2["kp_id"] = kp.get('id')
            report["level_2_results"].append(l2)
        
        # Level 3: 语义相关性
        anchor_text = get_anchor_text(anchor, paper_text, section_skeleton)
        l3 = validate_semantic_relevance(content, anchor_text)
        l3["kp_id"] = kp.get('id')
        report["level_3_results"].append(l3)
    
    # 汇总
    l1_passed = sum(1 for r in report["level_1_results"] if r["status"] == "passed")
    l1_review = sum(1 for r in report["level_1_results"] if r["status"] == "needs_review")
    l2_passed = sum(1 for r in report["level_2_results"] if r["status"] == "passed")
    l3_passed = sum(1 for r in report["level_3_results"] if r["status"] == "passed")
    l3_review = sum(1 for r in report["level_3_results"] if r["status"] == "needs_review")
    sa_results = report["supporting_anchor_results"]
    sa_passed = sum(1 for r in sa_results if r["status"] == "passed")
    
    report["summary"] = {
        "level_1": {"passed": l1_passed, "needs_review": l1_review, "total": len(report["level_1_results"]), "rate": f"{l1_passed/len(report['level_1_results'])*100:.1f}%"},
        "level_2": {"passed": l2_passed, "total": len(report["level_2_results"]), "rate": f"{l2_passed/len(report['level_2_results'])*100:.1f}%" if report["level_2_results"] else "N/A"},
        "level_3": {"passed": l3_passed, "needs_review": l3_review, "total": len(report["level_3_results"]), "rate": f"{l3_passed/len(report['level_3_results'])*100:.1f}%"},
        "supporting_anchors": {"passed": sa_passed, "total": len(sa_results), "rate": f"{sa_passed/len(sa_results)*100:.1f}%" if sa_results else "N/A"},
    }
    
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()

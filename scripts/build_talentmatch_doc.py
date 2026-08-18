# -*- coding: utf-8 -*-
"""Generate TalentMatch overall technical Word document (clean single-pass)."""
from __future__ import annotations

import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from build_talentmatch_doc_chapters import write_all_chapters  # noqa: E402

DESKTOP = Path(r"C:\Users\34254\Desktop")
OUT = DESKTOP / "talentmatch_总文档.docx"
ASSETS = DESKTOP / "talentmatch_总文档_assets"
DIAG = ASSETS / "diagrams"
SHOT = ASSETS / "screenshots"

STATS = {
    "jobs": 546,
    "roles": 156,
    "edges": 1130,
    "hq": "100%",
    "sources": 4,
    "candidates": 14,
    "assessments": 8,
    "avg_match": "67%",
}


def set_run_font(run, *, east_asia: str, ascii_font: str = "Times New Roman", size_pt: float = 12, bold: bool = False):
    run.bold = bold
    run.font.size = Pt(size_pt)
    run.font.color.rgb = RGBColor(0, 0, 0)
    run.font.name = ascii_font
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn("w:ascii"), ascii_font)
    rFonts.set(qn("w:hAnsi"), ascii_font)
    rFonts.set(qn("w:eastAsia"), east_asia)
    rFonts.set(qn("w:cs"), ascii_font)


def set_para_format(p, *, first_indent: bool = True, center: bool = False, space_after: float = 0):
    pf = p.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.space_before = Pt(0)
    pf.space_after = Pt(space_after)
    if center:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pf.first_line_indent = Cm(0)
    else:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pf.first_line_indent = Pt(24) if first_indent else Cm(0)


def add_body(doc, text: str):
    p = doc.add_paragraph()
    set_para_format(p, first_indent=True, space_after=8)
    set_run_font(p.add_run(text), east_asia="宋体", size_pt=12, bold=False)
    return p


def add_center(doc, text: str, *, east_asia="宋体", size=12, bold=False, space_after=6):
    p = doc.add_paragraph()
    set_para_format(p, first_indent=False, center=True, space_after=space_after)
    set_run_font(p.add_run(text), east_asia=east_asia, size_pt=size, bold=bold)
    return p


def add_h(doc, text: str, level: int):
    style = {1: "Heading 1", 2: "Heading 2", 3: "Heading 3"}[level]
    p = doc.add_paragraph(style=style)
    set_para_format(p, first_indent=False, space_after=6)
    for r in list(p.runs):
        r.text = ""
    set_run_font(p.add_run(text), east_asia="黑体", size_pt=12, bold=True)
    return p


def add_caption(doc, text: str):
    p = doc.add_paragraph()
    set_para_format(p, first_indent=False, center=True, space_after=8)
    set_run_font(p.add_run(text), east_asia="宋体", size_pt=12, bold=False)
    return p


def add_figure(doc, path: Path, caption: str, width_cm: float = 15.5):
    if not path.exists():
        add_body(doc, f"（插图缺失：{path.name}，请从素材目录补入。）")
        add_caption(doc, caption)
        return
    p = doc.add_paragraph()
    set_para_format(p, first_indent=False, center=True)
    p.add_run().add_picture(str(path), width=Cm(width_cm))
    add_caption(doc, caption)


def _set_cell_border(cell, **edges):
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = OxmlElement("w:tcBorders")
    for edge, val in edges.items():
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), val["val"])
        el.set(qn("w:sz"), str(val["sz"]))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        tcBorders.append(el)
    tcPr.append(tcBorders)


def add_three_line_table(doc, headers, rows, col_widths=None):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    for j, h in enumerate(headers):
        cell = table.rows[0].cells[j]
        cell.text = ""
        p = cell.paragraphs[0]
        set_para_format(p, first_indent=False, center=True)
        set_run_font(p.add_run(h), east_asia="宋体", size_pt=12, bold=True)
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = table.rows[i + 1].cells[j]
            cell.text = ""
            p = cell.paragraphs[0]
            set_para_format(p, first_indent=False, center=True)
            set_run_font(p.add_run(str(val)), east_asia="宋体", size_pt=12, bold=False)
    n = len(table.rows)
    for i, row in enumerate(table.rows):
        for cell in row.cells:
            top = {"val": "single", "sz": "12"} if i == 0 else {"val": "nil", "sz": "0"}
            bottom = {"val": "single", "sz": "12"} if i == n - 1 else (
                {"val": "single", "sz": "6"} if i == 0 else {"val": "nil", "sz": "0"}
            )
            _set_cell_border(
                cell,
                top=top,
                bottom=bottom,
                left={"val": "nil", "sz": "0"},
                right={"val": "nil", "sz": "0"},
            )
    doc.add_paragraph()
    return table


def configure_doc(doc: Document):
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(1.98)
    sec.bottom_margin = Cm(1.83)
    sec.left_margin = Cm(2.29)
    sec.right_margin = Cm(1.98)
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    for name in ("Heading 1", "Heading 2", "Heading 3"):
        st = doc.styles[name]
        st.font.name = "Times New Roman"
        st.font.size = Pt(12)
        st.font.bold = True
        st.font.color.rgb = RGBColor(0, 0, 0)
        st._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")


def build():
    doc = Document()
    configure_doc(doc)

    for _ in range(4):
        doc.add_paragraph()
    add_center(doc, "岗位能力图谱与人才智能匹配平台", east_asia="黑体", size=16, bold=True, space_after=12)
    add_center(doc, "TalentMatch 总体技术文档", east_asia="黑体", size=14, bold=True, space_after=24)
    add_center(doc, "（封面信息留空）", east_asia="宋体", size=12, bold=False, space_after=8)
    for label in ("项目编号：", "参赛单位：", "团队成员：", "指导教师：", "日期："):
        add_center(doc, label, east_asia="宋体", size=12)
    doc.add_page_break()

    add_h(doc, "摘要", 1)
    add_body(
        doc,
        "公开招聘文本更新快、岗位名异构、能力要求随时间变化，传统关键词匹配难以同时给出可核对的能力结构与人岗依据；"
        "大模型生成又容易在缺少来源时出现虚构。针对赛题“多源异构数据驱动岗位和能力图谱构建与动态演化分析研究”（XH-202621），"
        "本文将问题聚焦为：如何在多源异构招聘数据上构建可演化的岗位能力表示，并形成可解释、可证据约束的人岗匹配。",
    )
    add_body(
        doc,
        "方法上，本文实现并整合三条可验证技术路径：多源字段统一与岗位/技能归一及质量门禁；岗位—技能—能力关系建模与按月需求聚合的历史演化观察；"
        "基于必备技能权重命中的匹配计分，并输出缺口、依据与低置信复核入口。系统以 React、FastAPI 与 Java 分析服务落地上述方法，"
        f"当前网站展示库含岗位 {STATS['jobs']} 条、岗位族 {STATS['roles']} 个、图谱关系 {STATS['edges']} 条。",
    )
    add_body(
        doc,
        "实验上，目前可报告 165 例确定性规则回归与 24 条岗位文本单标注者 holdout（技能抽取 F1=0.8125，岗位分类准确率=0.6667；非简历评测）。"
        "前者只说明规则未回退，后者只作早期诊断，均不等于赛题目标准确率。基线对比、消融与双人标注扩样仍为待完成工作。"
        f"演示集上已完成评估 {STATS['assessments']} 次，平均匹配度按评估记录计为 {STATS['avg_match']}。",
    )
    add_body(doc, "关键词：人岗匹配；岗位能力图谱；多源数据治理；可解释推荐；证据约束")

    add_h(doc, "Abstract", 1)
    add_body(
        doc,
        "Job postings change quickly and are heterogeneous across sources. Keyword matching rarely provides an auditable "
        "capability structure, while generative models may invent unsupported skills. For competition topic XH-202621, "
        "this work studies how to build an evolvable job-capability representation from multi-source hiring data and how "
        "to support explainable, evidence-constrained person-job matching.",
    )
    add_body(
        doc,
        "We implement three technical paths: schema unification with role/skill normalization and quality gating; a "
        "job-skill-capability graph with month-level historical demand aggregation; and a required-skill weighted hit "
        f"score with gap/evidence outputs. The live site currently shows {STATS['jobs']} jobs, {STATS['roles']} role "
        f"families, and {STATS['edges']} graph relations.",
    )
    add_body(
        doc,
        "Available evaluation includes 165 deterministic regression cases and a 24-sample single-annotator holdout "
        "(job-text skill F1=0.8125, job-category accuracy=0.6667; not a resume-extraction evaluation). These are not the competition target accuracy. Baselines, "
        f"ablations, and dual annotation remain future work. The demo set has {STATS['assessments']} assessments with "
        f"mean match score {STATS['avg_match']}.",
    )
    add_body(
        doc,
        "Keywords: person-job fit; job capability graph; multi-source data governance; explainable matching; evidence constraint",
    )
    doc.add_page_break()

    add_h(doc, "目录", 1)
    toc_lines = [
        "第1章 绪论",
        "  1.1 研究背景与问题",
        "  1.2 国内外相关研究",
        "  1.3 现有方法的不足与本文定位",
        "  1.4 本文工作与贡献",
        "  1.5 文档组织与竞赛评分对应",
        "第2章 数据与赛题任务",
        "  2.1 数据来源与网站展示口径",
        "  2.2 质量门禁与高质量口径",
        "  2.3 数据特征与任务难点",
        "  2.4 赛题任务拆解",
        "第3章 方法设计",
        "  3.1 多源岗位归一与能力要素抽取",
        "  3.2 岗位—技能—能力关系与动态表示",
        "  3.3 可解释人岗匹配",
        "  3.4 证据约束与幻觉防控",
        "  3.5 方法边界小结",
        "第4章 系统实现概要",
        "第5章 实验设计与现有结果",
        "第6章 应用展示与竞赛价值",
        "第7章 局限与展望",
        "参考文献",
        "附录A 赛题对照表",
        "附录B 部署摘要",
        "附录C 截图清单",
        "附录D 质量分算例",
        "附录E 答辩提纲",
        "附录F 符号术语表",
        "附录G 阅读建议",
    ]
    for line in toc_lines:
        p = doc.add_paragraph()
        set_para_format(p, first_indent=False)
        set_run_font(p.add_run(line), east_asia="宋体", size_pt=12)
    doc.add_page_break()

    write_all_chapters(
        doc,
        add_h,
        lambda text: add_body(doc, text),
        add_figure,
        lambda text: add_caption(doc, text),
        add_three_line_table,
        lambda text, **kw: add_center(doc, text, **kw),
        STATS,
        DIAG,
        SHOT,
        page_break=doc.add_page_break,
    )

    doc.save(str(OUT))
    texts = [p.text for p in doc.paragraphs if p.text.strip()]
    chars = sum(len(t) for t in texts)
    print("SAVED", OUT)
    print("chars", chars)
    print("tables", len(doc.tables), "images", len(doc.inline_shapes))
    print("page_estimate_text", chars // 700)
    print("has_plan_tag", "[规划中]" in "\n".join(texts))
    print("has_todo_tag", "[待开发]" in "\n".join(texts))
    print("ch1_count", sum(1 for t in texts if t == "第1章 项目概述"))


if __name__ == "__main__":
    build()

from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt


SOURCE = Path(r"C:\Users\34254\Desktop\TalentMatch2_仅第六章测试内容版.docx")
OUTPUT = Path(r"D:\2\TalentMatch2_仅第六章测试内容版_字体及精简表格.docx")

BODY_CN = "宋体"
HEADING_CN = "黑体"
LATIN = "Times New Roman"
FONT_SIZE = Pt(12)  # 小四

HEADING_RE = re.compile(r"^6(?:\.\d+)*\s+")

IMAGE_ALT_TEXTS = [
    "质量门禁总览截图，显示八项门禁全部通过",
    "内部成员注册页面截图",
    "注册验证码邮件截图",
    "验证码发送记录后台截图",
    "豆包模型调用成功记录截图",
    "DeepSeek 模型调用成功记录截图",
    "TalentMatch 人岗匹配与标注界面截图",
    "后端 pytest 全量回归与覆盖率截图",
    "前端门禁与关键业务回归截图",
]


def set_run_font(run, east_asia: str, *, bold: bool | None = None) -> None:
    run.font.name = LATIN
    run.font.size = FONT_SIZE
    if bold is not None:
        run.bold = bold
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.rFonts
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), LATIN)
    rfonts.set(qn("w:hAnsi"), LATIN)
    rfonts.set(qn("w:eastAsia"), east_asia)
    rfonts.set(qn("w:cs"), LATIN)


def set_style_font(style, east_asia: str, *, bold: bool | None = None) -> None:
    style.font.name = LATIN
    style.font.size = FONT_SIZE
    if bold is not None:
        style.font.bold = bold
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.rFonts
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), LATIN)
    rfonts.set(qn("w:hAnsi"), LATIN)
    rfonts.set(qn("w:eastAsia"), east_asia)
    rfonts.set(qn("w:cs"), LATIN)


def is_heading(paragraph) -> bool:
    return bool(HEADING_RE.match(paragraph.text.strip()))


def format_document_paragraph(paragraph) -> None:
    heading = is_heading(paragraph)
    for run in paragraph.runs:
        set_run_font(run, HEADING_CN if heading else BODY_CN, bold=True if heading else None)

    if heading:
        paragraph.paragraph_format.keep_with_next = True
        paragraph.paragraph_format.space_before = Pt(12)
        paragraph.paragraph_format.space_after = Pt(6)


def format_table(table) -> None:
    first_row_properties = table.rows[0]._tr.get_or_add_trPr()
    if first_row_properties.find(qn("w:tblHeader")) is None:
        table_header = OxmlElement("w:tblHeader")
        table_header.set(qn("w:val"), "true")
        first_row_properties.append(table_header)
    for row_index, row in enumerate(table.rows):
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
                paragraph.paragraph_format.space_before = Pt(0)
                paragraph.paragraph_format.space_after = Pt(0)
                for run in paragraph.runs:
                    set_run_font(
                        run,
                        HEADING_CN if row_index == 0 else BODY_CN,
                        bold=True if row_index == 0 else None,
                    )


def add_prose_before_table(doc: Document, table, label: str, text: str) -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.first_line_indent = Pt(24)
    paragraph.paragraph_format.line_spacing = 1.5
    paragraph.paragraph_format.space_after = Pt(6)
    lead = paragraph.add_run(label)
    lead.bold = True
    set_run_font(lead, BODY_CN, bold=True)
    content = paragraph.add_run(text)
    set_run_font(content, BODY_CN)
    table._element.addprevious(paragraph._element)


def rows(table) -> list[list[str]]:
    return [[cell.text.strip().replace("\n", "；") for cell in row.cells] for row in table.rows]


def environment_prose(table) -> tuple[str, str]:
    data = rows(table)[1:]
    values = {row[0]: row[1:] for row in data}
    text = (
        f"操作系统为 {values['操作系统'][0]}，用于{values['操作系统'][1]}；"
        f"Python 版本为 {values['Python'][0]}，用于{values['Python'][1]}；"
        f"Node.js 版本为 {values['Node.js'][0]}，用于{values['Node.js'][1]}。"
        f"测试日期为 {values['测试日期'][0]}，{values['测试日期'][1]}；"
        f"证据编号为 {values['证据编号'][0]}，{values['证据编号'][1]}。"
    )
    return "测试环境：", text


def case_table_prose(table, label: str) -> tuple[str, str]:
    data = rows(table)[1:]
    parts = []
    for row in data:
        case_id, scenario, expected, actual, result = row
        parts.append(
            f"{case_id} 针对“{scenario}”，预期{expected}，实际{actual}，结论为{result}"
        )
    return label, "；".join(parts) + "。"


def execution_prose(table) -> tuple[str, str]:
    data = rows(table)[1:]
    parts = [f"{name}执行{scope}，耗时{duration}，结果{result}" for name, scope, duration, result in data]
    return "自动化回归结果：", "；".join(parts) + "。"


def defect_prose(table) -> tuple[str, str]:
    data = rows(table)[1:]
    parts = [
        f"针对“{defect}”，通过“{found}”定位问题，修复内容为“{fix}”，回归结果为“{result}”"
        for defect, found, fix, result in data
    ]
    return "缺陷修复与回归：", "；".join(parts) + "。"


def remove_table(table) -> None:
    parent = table._element.getparent()
    parent.remove(table._element)


def set_image_alt_text(doc: Document) -> None:
    drawing_properties = doc.element.body.xpath(".//wp:docPr")
    if len(drawing_properties) != len(IMAGE_ALT_TEXTS):
        raise RuntimeError(
            f"Expected {len(IMAGE_ALT_TEXTS)} images, found {len(drawing_properties)}"
        )
    for properties, description in zip(drawing_properties, IMAGE_ALT_TEXTS, strict=True):
        properties.set("descr", description)
        properties.set("title", description)


def main() -> None:
    if not SOURCE.exists():
        raise FileNotFoundError(SOURCE)

    doc = Document(SOURCE)
    original_tables = list(doc.tables)
    if len(original_tables) != 11:
        raise RuntimeError(f"Expected 11 tables, found {len(original_tables)}")

    conversions = {
        0: environment_prose(original_tables[0]),
        2: case_table_prose(original_tables[2], "账号注册、登录与权限测试："),
        3: case_table_prose(original_tables[3], "岗位浏览、检索与图谱测试："),
        4: case_table_prose(original_tables[4], "简历上传与解析测试："),
        5: case_table_prose(original_tables[5], "人岗匹配与差距诊断测试："),
        6: case_table_prose(original_tables[6], "学习路径与评估报告测试："),
        7: case_table_prose(original_tables[7], "数据采集、存储与去重测试："),
        8: case_table_prose(original_tables[8], "检索与 RAG 控制逻辑测试："),
        9: execution_prose(original_tables[9]),
        10: defect_prose(original_tables[10]),
    }

    for table_index, (label, text) in conversions.items():
        table = original_tables[table_index]
        add_prose_before_table(doc, table, label, text)
        remove_table(table)

    set_style_font(doc.styles["Normal"], BODY_CN)
    for style_name in ("Heading 1", "Heading 2", "Heading 3"):
        if style_name in doc.styles:
            set_style_font(doc.styles[style_name], HEADING_CN, bold=True)

    for paragraph in doc.paragraphs:
        format_document_paragraph(paragraph)

    for table in doc.tables:
        format_table(table)

    set_image_alt_text(doc)

    for section in doc.sections:
        for paragraph in section.header.paragraphs:
            format_document_paragraph(paragraph)
        for paragraph in section.footer.paragraphs:
            format_document_paragraph(paragraph)

    doc.save(OUTPUT)

    check = Document(OUTPUT)
    heading_count = sum(1 for paragraph in check.paragraphs if is_heading(paragraph))
    print(f"OUTPUT={OUTPUT}")
    print(f"PARAGRAPHS={len(check.paragraphs)} TABLES={len(check.tables)} IMAGES={len(check.inline_shapes)}")
    print(f"HEADINGS={heading_count} CONVERTED_TABLES={len(conversions)}")


if __name__ == "__main__":
    main()

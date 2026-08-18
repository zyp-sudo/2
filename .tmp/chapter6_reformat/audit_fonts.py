from pathlib import Path
import re

from docx import Document
from docx.oxml.ns import qn


DOCX = Path(r"D:\2\TalentMatch2_仅第六章测试内容版_字体及精简表格.docx")
HEADING_RE = re.compile(r"^6(?:\.\d+)*\s+")


def font_info(run):
    rpr = run._element.rPr
    rfonts = rpr.rFonts if rpr is not None else None
    east_asia = rfonts.get(qn("w:eastAsia")) if rfonts is not None else None
    ascii_font = rfonts.get(qn("w:ascii")) if rfonts is not None else None
    size = run.font.size.pt if run.font.size is not None else None
    return east_asia, ascii_font, size


def check_runs(runs, expected_cn, context, violations):
    for run in runs:
        if not run.text.strip():
            continue
        east_asia, ascii_font, size = font_info(run)
        if east_asia != expected_cn or ascii_font != "Times New Roman" or size != 12.0:
            violations.append((context, run.text[:40], east_asia, ascii_font, size))


doc = Document(DOCX)
violations = []
for index, paragraph in enumerate(doc.paragraphs):
    expected = "黑体" if HEADING_RE.match(paragraph.text.strip()) else "宋体"
    check_runs(paragraph.runs, expected, f"paragraph:{index}", violations)

for table_index, table in enumerate(doc.tables):
    for row_index, row in enumerate(table.rows):
        expected = "黑体" if row_index == 0 else "宋体"
        for cell_index, cell in enumerate(row.cells):
            for paragraph_index, paragraph in enumerate(cell.paragraphs):
                check_runs(
                    paragraph.runs,
                    expected,
                    f"table:{table_index}/row:{row_index}/cell:{cell_index}/p:{paragraph_index}",
                    violations,
                )

print(f"TABLES={len(doc.tables)} IMAGES={len(doc.inline_shapes)} VIOLATIONS={len(violations)}")
for violation in violations[:20]:
    print(violation)

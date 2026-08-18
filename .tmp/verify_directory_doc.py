import json
from pathlib import Path
from zipfile import ZipFile

from docx import Document
from docx.oxml.ns import qn


root = Path(r"D:\2")
docx_path = root / "TalentMatch_项目说明书_目录对齐补全版.docx"
assignment_path = root / "TalentMatch_目录逐项分工与完成度.md"
outline = json.loads((root / ".tmp" / "outline.json").read_text(encoding="utf-8"))
doc = Document(docx_path)

heading_texts = [p.text.strip() for p in doc.paragraphs if p.style and p.style.name.startswith("Heading")]
missing_headings = [f"{number} {title}" for number, title in outline if f"{number} {title}" not in heading_texts]
level3_expected = [number for number, _ in outline if number.count(".") == 2]
level3_actual = [text for text in heading_texts if any(text.startswith(number + " ") for number in level3_expected)]

geometry_errors = []
for index, table in enumerate(doc.tables, start=1):
    grid_widths = [int(col.get(qn("w:w"))) for col in table._tbl.tblGrid.findall(qn("w:gridCol"))]
    tbl_w_node = table._tbl.tblPr.find(qn("w:tblW"))
    tbl_w = int(tbl_w_node.get(qn("w:w"))) if tbl_w_node is not None else None
    if tbl_w != sum(grid_widths):
        geometry_errors.append({"table": index, "issue": "tblW/grid mismatch", "tblW": tbl_w, "grid": sum(grid_widths)})
    for row_index, row in enumerate(table.rows, start=1):
        widths = []
        for cell in row.cells:
            tc_w = cell._tc.get_or_add_tcPr().find(qn("w:tcW"))
            widths.append(int(tc_w.get(qn("w:w"))) if tc_w is not None else None)
        if widths != grid_widths:
            geometry_errors.append({"table": index, "row": row_index, "issue": "tcW/grid mismatch", "tcW": widths, "grid": grid_widths})
            break

with ZipFile(docx_path) as archive:
    images = [name for name in archive.namelist() if name.startswith("word/media/")]

assignment = assignment_path.read_text(encoding="utf-8")
assignment_rows = sum(1 for line in assignment.splitlines() if line.startswith("| ") and not line.startswith("|---")) - 1
text = "\n".join(p.text for p in doc.paragraphs)
result = {
    "outline_items_expected": len(outline),
    "missing_outline_headings": missing_headings,
    "level3_expected": len(level3_expected),
    "level3_actual": len(level3_actual),
    "tables": len(doc.tables),
    "table_geometry_errors": geometry_errors,
    "embedded_images": len(images),
    "fact_checklist_leaked_into_body": "事实待核验清单" in text,
    "assignment_rows": assignment_rows,
    "assignment_has_unfinished_boundaries": "仍不能写成‘已完成’的工程事项" in assignment,
    "pass": not missing_headings and len(level3_actual) == 84 and not geometry_errors and len(images) == 3 and "事实待核验清单" not in text,
}
print(json.dumps(result, ensure_ascii=False, indent=2))

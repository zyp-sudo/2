from pathlib import Path
import json
import re
from docx import Document
from docx.oxml.ns import qn

path = Path(r"D:\2\TalentMatch2_仅第六章测试内容版_正文及图片优化定稿版.docx")
doc = Document(path)

paragraphs = [p.text for p in doc.paragraphs]
headings = [t for t in paragraphs if re.match(r"^6(?:\.\d+)*\s+", t.strip())]
flag_terms = ["：", "尚未覆盖", "不等同于", "不是独立", "只衡量", "证据边界", "测试结论与边界"]
flags = {term: [i for i, text in enumerate(paragraphs) if term in text] for term in flag_terms}

images = []
for index, shape in enumerate(doc.inline_shapes, start=1):
    images.append({
        "index": index,
        "width_in": round(shape.width / 914400, 3),
        "height_in": round(shape.height / 914400, 3),
    })

font_issues = []
for p_index, paragraph in enumerate(doc.paragraphs):
    is_heading = bool(re.match(r"^6(?:\.\d+)*\s+", paragraph.text.strip()))
    expected_east_asia = "黑体" if is_heading else "宋体"
    for r_index, run in enumerate(paragraph.runs):
        if not run.text:
            continue
        fonts = run._element.get_or_add_rPr().get_or_add_rFonts()
        size = run.font.size.pt if run.font.size else None
        actual = {
            "eastAsia": fonts.get(qn("w:eastAsia")),
            "ascii": fonts.get(qn("w:ascii")),
            "hAnsi": fonts.get(qn("w:hAnsi")),
            "size": size,
        }
        if actual["eastAsia"] != expected_east_asia or actual["ascii"] != "Times New Roman" or actual["hAnsi"] != "Times New Roman" or size != 12:
            font_issues.append({"paragraph": p_index, "run": r_index, "actual": actual, "text": run.text[:30]})

result = {
    "paragraph_count": len(paragraphs),
    "table_count": len(doc.tables),
    "image_count": len(doc.inline_shapes),
    "heading_count": len(headings),
    "headings": headings,
    "flags": flags,
    "font_issue_count": len(font_issues),
    "font_issues": font_issues[:10],
    "images": images,
}
print(json.dumps(result, ensure_ascii=True, indent=2))

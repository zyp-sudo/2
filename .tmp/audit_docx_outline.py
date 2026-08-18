import json
import re
import sys
from pathlib import Path

from docx import Document


def heading_level(paragraph):
    style = (paragraph.style.name or "") if paragraph.style else ""
    match = re.search(r"(?:Heading|标题)\s*([1-9])", style, re.I)
    if match:
        return int(match.group(1))
    text = paragraph.text.strip()
    match = re.match(r"^(\d+(?:\.\d+){0,2})(?:\s+|[、.．])", text)
    if match:
        return match.group(1).count(".") + 1
    return None


for name in sys.argv[1:]:
    path = Path(name)
    doc = Document(path)
    entries = []
    current = None
    for index, paragraph in enumerate(doc.paragraphs):
        text = paragraph.text.strip()
        level = heading_level(paragraph)
        if level is not None and text:
            if current:
                entries.append(current)
            current = {
                "index": index,
                "level": level,
                "heading": text,
                "body_chars": 0,
                "body_paragraphs": 0,
            }
        elif current and text:
            current["body_chars"] += len(text)
            current["body_paragraphs"] += 1
    if current:
        entries.append(current)
    print(json.dumps({
        "file": str(path),
        "paragraphs": len(doc.paragraphs),
        "tables": len(doc.tables),
        "headings": entries,
    }, ensure_ascii=False))

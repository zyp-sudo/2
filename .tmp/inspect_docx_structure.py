from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn


def paragraph_has_drawing(paragraph) -> bool:
    return bool(paragraph._p.xpath('.//w:drawing | .//w:pict'))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser()
    parser.add_argument("docx", type=Path)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--end", type=int)
    args = parser.parse_args()

    doc = Document(args.docx)
    end = len(doc.paragraphs) if args.end is None else min(args.end, len(doc.paragraphs))
    print(json.dumps({
        "path": str(args.docx),
        "paragraphs": len(doc.paragraphs),
        "tables": len(doc.tables),
        "sections": len(doc.sections),
        "inline_shapes": len(doc.inline_shapes),
    }, ensure_ascii=False))
    for index in range(max(args.start, 0), end):
        paragraph = doc.paragraphs[index]
        text = paragraph.text.replace("\t", "\\t").strip()
        if not text and not paragraph_has_drawing(paragraph):
            continue
        style = paragraph.style.name if paragraph.style else ""
        drawing = " [DRAWING]" if paragraph_has_drawing(paragraph) else ""
        print(f"P{index:04d}\t{style}\t{text}{drawing}")

    print("TABLE_SUMMARY")
    for index, table in enumerate(doc.tables):
        sample = []
        for row in table.rows[:3]:
            sample.append([cell.text.replace("\n", " / ").strip()[:120] for cell in row.cells])
        print(json.dumps({"index": index, "rows": len(table.rows), "cols": len(table.columns), "sample": sample}, ensure_ascii=False))


if __name__ == "__main__":
    main()

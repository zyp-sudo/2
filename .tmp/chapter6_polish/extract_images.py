from __future__ import annotations

import posixpath
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


DOCX = Path(r"D:\2\TalentMatch2_仅第六章测试内容版_字体及精简表格.docx")
OUT_DIR = Path(r"D:\2\.tmp\chapter6_polish\extracted")

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(DOCX) as package:
        document = ET.fromstring(package.read("word/document.xml"))
        relationships = ET.fromstring(package.read("word/_rels/document.xml.rels"))
        rel_targets = {
            rel.attrib["Id"]: rel.attrib["Target"]
            for rel in relationships.findall("pr:Relationship", NS)
            if rel.attrib.get("Type", "").endswith("/image")
        }

        drawings = document.findall(".//w:drawing", NS)
        for index, drawing in enumerate(drawings, 1):
            blip = drawing.find(".//a:blip", NS)
            extent = drawing.find(".//wp:extent", NS)
            properties = drawing.find(".//wp:docPr", NS)
            rel_id = blip.attrib[f"{{{NS['r']}}}embed"]
            target = posixpath.normpath(posixpath.join("word", rel_targets[rel_id]))
            extension = Path(target).suffix.lower()
            output = OUT_DIR / f"{index:02d}{extension}"
            output.write_bytes(package.read(target))
            cx = int(extent.attrib["cx"]) if extent is not None else 0
            cy = int(extent.attrib["cy"]) if extent is not None else 0
            print(
                f"{index:02d} target={target} output={output.name} "
                f"display_in={cx / 914400:.2f}x{cy / 914400:.2f} "
                f"name={properties.attrib.get('name', '') if properties is not None else ''} "
                f"descr={properties.attrib.get('descr', '') if properties is not None else ''}"
            )


if __name__ == "__main__":
    main()

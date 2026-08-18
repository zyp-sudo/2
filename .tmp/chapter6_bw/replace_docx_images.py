from __future__ import annotations

import hashlib
import io
import posixpath
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image


ROOT = Path(r"D:\2")
SOURCE_DOCX = ROOT / "TalentMatch2_仅第六章测试内容版.docx"
OUTPUT_DOCX = ROOT / "TalentMatch2_仅第六章测试内容版_黑白图片.docx"
EVIDENCE_DIR = ROOT / "outputs" / "chapter6-test-evidence"

SOURCE_IMAGES = [
    EVIDENCE_DIR / "01-quality-gates.png",
    EVIDENCE_DIR / "02-backend-pytest.png",
    EVIDENCE_DIR / "03-frontend-business.png",
]
BW_IMAGES = [
    EVIDENCE_DIR / "01-quality-gates-bw.png",
    EVIDENCE_DIR / "02-backend-pytest-bw.png",
    EVIDENCE_DIR / "03-frontend-business-bw.png",
]

NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def make_grayscale(source: Path, destination: Path) -> tuple[int, int]:
    with Image.open(source) as image:
        image.load()
        size = image.size
        grayscale = image.convert("L")
        grayscale.save(destination, format="PNG", optimize=True)

    with Image.open(destination) as check:
        check.load()
        if check.size != size or check.mode != "L":
            raise RuntimeError(f"Invalid grayscale output: {destination}")
    return size


def ordered_image_parts(docx_path: Path) -> list[str]:
    with zipfile.ZipFile(docx_path) as package:
        document = ET.fromstring(package.read("word/document.xml"))
        relationships = ET.fromstring(package.read("word/_rels/document.xml.rels"))

    rel_targets = {
        rel.attrib["Id"]: rel.attrib["Target"]
        for rel in relationships.findall("pr:Relationship", NS)
        if rel.attrib.get("Type", "").endswith("/image")
    }

    ordered_rel_ids: list[str] = []
    embed_attr = f"{{{NS['r']}}}embed"
    for blip in document.findall(".//a:blip", NS):
        rel_id = blip.attrib.get(embed_attr)
        if rel_id and rel_id in rel_targets and rel_id not in ordered_rel_ids:
            ordered_rel_ids.append(rel_id)

    parts = [
        posixpath.normpath(posixpath.join("word", rel_targets[rel_id]))
        for rel_id in ordered_rel_ids
    ]
    if len(parts) != 3:
        raise RuntimeError(f"Expected exactly 3 document images, found {len(parts)}: {parts}")
    return parts


def replace_images(source_docx: Path, destination_docx: Path, images: list[Path]) -> list[str]:
    parts = ordered_image_parts(source_docx)
    replacements = {part: image.read_bytes() for part, image in zip(parts, images, strict=True)}

    with zipfile.ZipFile(source_docx, "r") as source, zipfile.ZipFile(
        destination_docx, "w", compression=zipfile.ZIP_DEFLATED
    ) as destination:
        for info in source.infolist():
            payload = replacements.get(info.filename, source.read(info.filename))
            destination.writestr(info, payload)
    return parts


def verify_embedded_grayscale(docx_path: Path, parts: list[str]) -> None:
    with zipfile.ZipFile(docx_path) as package:
        for part in parts:
            with Image.open(io.BytesIO(package.read(part))) as image:
                image.load()
                if image.mode != "L":
                    raise RuntimeError(f"Embedded image is not strict grayscale: {part}, mode={image.mode}")


def main() -> None:
    for required in [SOURCE_DOCX, *SOURCE_IMAGES]:
        if not required.exists():
            raise FileNotFoundError(required)

    for source, destination in zip(SOURCE_IMAGES, BW_IMAGES, strict=True):
        size = make_grayscale(source, destination)
        print(f"GRAYSCALE {source.name} -> {destination.name} size={size[0]}x{size[1]}")

    parts = replace_images(SOURCE_DOCX, OUTPUT_DOCX, BW_IMAGES)
    verify_embedded_grayscale(OUTPUT_DOCX, parts)

    for part, image in zip(parts, BW_IMAGES, strict=True):
        print(f"EMBEDDED {image.name} -> {part}")
    print(f"OUTPUT {OUTPUT_DOCX}")
    print(f"SHA256 {sha256(OUTPUT_DOCX)}")


if __name__ == "__main__":
    main()

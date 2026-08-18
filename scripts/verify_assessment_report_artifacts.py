"""Structural and privacy checks for generated TalentMatch report artifacts."""

from __future__ import annotations

import argparse
import json
import re
import zipfile
from pathlib import Path

from pypdf import PdfReader


PII_PATTERNS = {
    "email": re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I),
    "mobile": re.compile(r"(?:\+?86[- ]?)?1[3-9]\d{9}"),
    "id_number": re.compile(r"\d{17}[0-9X]", re.I),
}
REQUIRED_TEXT = (
    "人岗匹配评估报告",
    "目标岗位",
    "数据时间",
    "简历解析状态",
    "匹配总分",
    "维度评分",
    "命中证据",
    "关键缺口",
    "风险提示",
    "学习建议",
    "不构成录用结论",
)


def docx_text_and_metadata(path: Path) -> tuple[str, str]:
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        story_names = [name for name in names if name == "word/document.xml" or name.startswith("word/header") or name.startswith("word/footer")]
        text = "\n".join(archive.read(name).decode("utf-8", errors="replace") for name in story_names)
        metadata = archive.read("docProps/core.xml").decode("utf-8", errors="replace") if "docProps/core.xml" in names else ""
    return text, metadata


def find_pii(text: str, forbidden: list[str]) -> list[str]:
    findings = [name for name, pattern in PII_PATTERNS.items() if pattern.search(text)]
    findings.extend(f"forbidden:{value}" for value in forbidden if value and value in text)
    return findings


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--docx", type=Path, required=True)
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--forbid", action="append", default=[])
    args = parser.parse_args()

    docx_text, docx_metadata = docx_text_and_metadata(args.docx)
    pdf_reader = PdfReader(args.pdf)
    pdf_text = "\n".join(page.extract_text() or "" for page in pdf_reader.pages)
    results = {
        "docx": {
            "bytes": args.docx.stat().st_size,
            "required_text_missing": [item for item in REQUIRED_TEXT if item not in docx_text],
            "privacy_findings": find_pii(docx_text, args.forbid),
            "metadata_has_personal_author": bool(re.search(r"<(?:dc:creator|cp:lastModifiedBy)>(?!TalentMatch)[^<]+", docx_metadata)),
        },
        "pdf": {
            "bytes": args.pdf.stat().st_size,
            "pages": len(pdf_reader.pages),
            "required_text_missing": [item for item in REQUIRED_TEXT if item not in pdf_text],
            "privacy_findings": find_pii(pdf_text, args.forbid),
            "author": str((pdf_reader.metadata or {}).get("/Author", "")),
        },
    }
    passed = (
        not results["docx"]["required_text_missing"]
        and not results["docx"]["privacy_findings"]
        and not results["docx"]["metadata_has_personal_author"]
        and not results["pdf"]["required_text_missing"]
        and not results["pdf"]["privacy_findings"]
        and results["pdf"]["author"] == "TalentMatch"
    )
    results["passed"] = passed
    print(json.dumps(results, ensure_ascii=False, indent=2))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()


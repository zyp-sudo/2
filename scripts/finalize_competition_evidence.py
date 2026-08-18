"""Finalize hashes and create the submit-ready TalentMatch evidence ZIP."""

from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def package_files(evidence_dir: Path, zip_path: Path) -> list[Path]:
    excluded_names = {zip_path.name, "output_hashes.json"}
    return sorted(
        path
        for path in evidence_dir.rglob("*")
        if path.is_file()
        and path.name not in excluded_names
        and not path.name.endswith(".inspect.ndjson")
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", default="outputs/competition_evidence_546")
    parser.add_argument("--zip-name", default="TalentMatch_竞赛评测证据包_546.zip")
    args = parser.parse_args()

    evidence_dir = Path(args.evidence_dir).resolve()
    zip_path = evidence_dir / args.zip_name
    document_path = evidence_dir / "TalentMatch_国赛项目说明书_评测证据更新版.docx"
    audit_path = evidence_dir / "document_number_audit.json"

    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    audit["final_document"]["sha256"] = sha256(document_path)
    audit["finalized_after_word_field_update"] = True
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")

    freeze = json.loads((evidence_dir / "freeze_manifest.json").read_text(encoding="utf-8"))
    package_manifest = {
        "package": "TalentMatch 546-job frozen competition evaluation evidence",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": freeze.get("git", {}).get("commit"),
        "formal_metrics_status": "blocked",
        "formal_metrics": None,
        "blockers": [
            "37 of 40 legacy qrel job IDs are expired",
            "2 of 4 legacy queries have no surviving labels",
            "only one reviewer is declared and zero complete dual-annotation pairs exist",
        ],
    }
    manifest_path = evidence_dir / "package_manifest.json"
    manifest_path.write_text(json.dumps(package_manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    hashes = {
        str(path.relative_to(evidence_dir)).replace("\\", "/"): {
            "sha256": sha256(path),
            "bytes": path.stat().st_size,
        }
        for path in package_files(evidence_dir, zip_path)
    }
    hashes_path = evidence_dir / "output_hashes.json"
    hashes_path.write_text(json.dumps(hashes, ensure_ascii=False, indent=2), encoding="utf-8")

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in package_files(evidence_dir, zip_path) + [hashes_path]:
            archive.write(path, path.relative_to(evidence_dir))

    print(
        json.dumps(
            {
                "zip": str(zip_path),
                "sha256": sha256(zip_path),
                "files": len(hashes) + 1,
                "bytes": zip_path.stat().st_size,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

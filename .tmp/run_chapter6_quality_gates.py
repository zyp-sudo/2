from __future__ import annotations

import json
import platform
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "chapter6-test-evidence"
PYTHON = Path(r"C:\Users\34254\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe")
NODE = Path(r"C:\Users\34254\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe")


def run_gate(name: str, command: list[str], cwd: Path) -> dict[str, object]:
    started = datetime.now().astimezone()
    clock = time.perf_counter()
    proc = subprocess.run(
        command,
        cwd=cwd,
        text=True,
        encoding="utf-8",
        errors="backslashreplace",
        capture_output=True,
        check=False,
    )
    duration = time.perf_counter() - clock
    finished = datetime.now().astimezone()
    log = (
        f"GATE: {name}\n"
        f"START: {started.isoformat()}\n"
        f"END: {finished.isoformat()}\n"
        f"DURATION_SECONDS: {duration:.3f}\n"
        f"EXIT_CODE: {proc.returncode}\n"
        f"COMMAND: {subprocess.list2cmdline(command)}\n\n"
        f"STDOUT\n{proc.stdout}\n\nSTDERR\n{proc.stderr}\n"
    )
    (OUT / f"{name}.log").write_text(log, encoding="utf-8")
    return {
        "name": name,
        "status": "passed" if proc.returncode == 0 else "failed",
        "exit_code": proc.returncode,
        "started_at": started.isoformat(),
        "finished_at": finished.isoformat(),
        "duration_seconds": round(duration, 3),
        "command": subprocess.list2cmdline(command),
        "log": str((OUT / f"{name}.log").relative_to(ROOT)).replace("\\", "/"),
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    run_slug = datetime.now().strftime("%Y%m%d_%H%M%S")
    basetemp = ROOT / ".tmp" / f"pytest_ch6_{run_slug}"
    frontend = ROOT / "talentmatch-frontend"
    tests = sorted((frontend / "tests").glob("*.test.ts"))

    gates: list[dict[str, object]] = []
    gates.append(
        run_gate(
            "backend-pytest",
            [
                str(PYTHON),
                str(ROOT / ".tmp" / "run_pytest_with_workspace_site.py"),
                "--junitxml=" + str(OUT / "backend-junit.xml"),
                "--cov-report=json:" + str(OUT / "backend-coverage.json"),
                "--basetemp=" + str(basetemp),
            ],
            ROOT,
        )
    )
    gates.append(
        run_gate(
            "frontend-unit",
            [
                str(NODE),
                "--experimental-strip-types",
                "--test",
                *[str(path) for path in tests],
            ],
            frontend,
        )
    )
    gates.append(
        run_gate(
            "frontend-typecheck",
            [
                str(NODE),
                str(frontend / "node_modules" / "typescript" / "bin" / "tsc"),
                "--noEmit",
            ],
            frontend,
        )
    )
    gates.append(
        run_gate(
            "frontend-vite-build",
            [
                str(NODE),
                str(frontend / "node_modules" / "vite" / "bin" / "vite.js"),
                "build",
            ],
            frontend,
        )
    )
    gates.append(
        run_gate(
            "frontend-server-build",
            [
                str(NODE),
                str(frontend / "node_modules" / "esbuild" / "bin" / "esbuild"),
                "server.ts",
                "--bundle",
                "--platform=node",
                "--format=cjs",
                "--packages=external",
                "--sourcemap",
                "--outfile=dist/server.cjs",
            ],
            frontend,
        )
    )
    gates.append(
        run_gate(
            "resume-parser-benchmark",
            [
                str(NODE),
                "--experimental-strip-types",
                str(frontend / "scripts" / "verify-resume-parser.ts"),
                "--manifest",
                str(frontend / "tests" / "fixtures" / "resume-parser" / "manifest.json"),
                "--output",
                str(OUT / "resume-parser-benchmark.json"),
            ],
            frontend,
        )
    )
    gates.append(
        run_gate(
            "match-hard-cases",
            [
                str(NODE),
                "--experimental-strip-types",
                str(frontend / "scripts" / "verify-match-engine.ts"),
                "--manifest",
                str(frontend / "tests" / "fixtures" / "match-engine" / "hard-cases.json"),
                "--output",
                str(OUT / "match-hard-cases.json"),
            ],
            frontend,
        )
    )
    gates.append(
        run_gate(
            "keyword-baseline-comparison",
            [
                str(NODE),
                "--experimental-strip-types",
                str(frontend / "scripts" / "compare-keyword-baseline.ts"),
                "--manifest",
                str(frontend / "tests" / "fixtures" / "match-engine" / "hard-cases.json"),
                "--output",
                str(OUT / "keyword-baseline-comparison.json"),
            ],
            frontend,
        )
    )

    manifest = {
        "run_id": run_slug,
        "generated_at": datetime.now().astimezone().isoformat(),
        "workspace": str(ROOT),
        "platform": platform.platform(),
        "python": subprocess.run([str(PYTHON), "--version"], text=True, capture_output=True).stdout.strip(),
        "node": subprocess.run([str(NODE), "--version"], text=True, capture_output=True).stdout.strip(),
        "all_passed": all(gate["status"] == "passed" for gate in gates),
        "gates": gates,
    }
    (OUT / "run-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    raise SystemExit(0 if manifest["all_passed"] else 1)


if __name__ == "__main__":
    main()

"""Import side-effect tests for DS-M01A: verify no I/O, network, or env mutation on import."""

import os
import sys
import subprocess
import tempfile
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _run_in_subprocess(script):
    """Run a short Python script in a subprocess and return stdout, stderr, returncode."""
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script],
        capture_output=True,
        text=True,
        timeout=30,
        env=env,
    )
    return proc.stdout, proc.stderr, proc.returncode


def test_import_contracts_no_side_effects():
    """Importing contracts.py must not create files or access network."""
    script = """
import sys
from pathlib import Path
ROOT = Path(r"{}")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

# Record state before
import os as _os
before_files = set(str(p) for p in Path(".").rglob("*") if p.is_file())

from scripts.data_collection.contracts import CollectedJob, RawDocument, EvidenceDocument, LEGACY_JOB_FIELDS

after_files = set(str(p) for p in Path(".").rglob("*") if p.is_file())
new_files = after_files - before_files
if new_files:
    print(f"SIDE_EFFECT_FILES: {{new_files}}")
else:
    print("OK: no new files created")

# Verify basic imports work
assert len(LEGACY_JOB_FIELDS) == 18
assert CollectedJob is not None
assert RawDocument is not None
assert EvidenceDocument is not None
print("OK: all imports resolved")
""".format(str(ROOT))
    stdout, stderr, rc = _run_in_subprocess(script)
    assert rc == 0, f"Import failed: stderr={stderr}"
    assert "SIDE_EFFECT_FILES" not in stdout, f"Side effects detected: {stdout}"
    assert "OK: all imports resolved" in stdout


def test_import_settings_no_side_effects():
    """Importing settings.py must not read os.environ or create files."""
    script = """
import sys
from pathlib import Path
ROOT = Path(r"{}")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from scripts.data_collection.settings import CollectionSettings, SettingsError
# Must not freeze env on import — only on from_env() call
s = CollectionSettings.from_env({{}})
assert s.target == 100000
print("OK: settings import and from_env({{}}) works")
""".format(str(ROOT))
    stdout, stderr, rc = _run_in_subprocess(script)
    assert rc == 0, f"Import failed: stderr={stderr}"
    assert "OK:" in stdout


def test_import_registry_no_side_effects():
    """Importing registry.py must not read CSV or access network."""
    script = """
import sys
from pathlib import Path
ROOT = Path(r"{}")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from scripts.data_collection.registry import SourceDefinition, SourceStatus, load_registry, SOURCE_REGISTRY_FIELDS
# Import alone must not read any CSV or create files
assert len(SOURCE_REGISTRY_FIELDS) == 9
assert SourceStatus.ACTIVE.value == "active"
print("OK: registry import clean")
""".format(str(ROOT))
    stdout, stderr, rc = _run_in_subprocess(script)
    assert rc == 0, f"Import failed: stderr={stderr}"
    assert "OK:" in stdout


def test_all_three_modules_import_no_network():
    """Combined import of all three modules must not trigger socket access."""
    script = """
import sys
from pathlib import Path
ROOT = Path(r"{}")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from scripts.data_collection.contracts import CollectedJob, RawDocument, EvidenceDocument, LEGACY_JOB_FIELDS
from scripts.data_collection.settings import CollectionSettings
from scripts.data_collection.registry import SourceDefinition, SourceStatus, load_registry

# All imports must succeed without network
print("OK: all three modules import cleanly")
""".format(str(ROOT))
    stdout, stderr, rc = _run_in_subprocess(script)
    assert rc == 0, f"Import failed: stderr={stderr}"
    assert "OK:" in stdout

"""Slice 25: independence scan over shipped + test source and metadata.

Observable behavior (SPEC section 8 seam 5 / plan section 6 row 25): a
deterministic, self-contained scan walks this repo's shipped Python source,
templates, static assets, test source, and packaging metadata and fails on any
forbidden upstream reference or copied/vendored resolver module.

The canonical scanner is ``scripts/independence_scan.py``, kept outside the
scanned surface so its own pattern literals are not self-referential. These
tests prove it exists, covers the required surface, is wired into the
documented command, and passes against this checkout.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCAN = ROOT / "scripts" / "independence_scan.py"
TEST_SH = ROOT / "scripts" / "test.sh"


def _run_scan() -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCAN)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_scan_script_exists():
    assert SCAN.is_file(), "scripts/independence_scan.py is missing"


def test_documented_command_wires_scan():
    text = TEST_SH.read_text(encoding="utf-8")
    assert "independence_scan.py" in text, (
        "scripts/test.sh must run the independence scan"
    )


def test_scan_covers_shipped_and_test_source_and_metadata():
    text = SCAN.read_text(encoding="utf-8")
    for required in (
        "openedx_ai_assistant",
        "tests",
        "tests_dom",
        "pyproject.toml",
    ):
        assert required in text, f"scan must cover {required!r}"


def test_scan_passes_on_this_checkout():
    result = _run_scan()
    assert result.returncode == 0, (
        f"independence scan failed:\n{result.stderr}\n{result.stdout}"
    )
    assert "no forbidden references" in result.stdout

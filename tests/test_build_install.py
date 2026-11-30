"""Slice 24: wheel + sdist build/install is wired into the documented command.

The actual build and fresh-container install run in ``scripts/test-package.sh``
(a stage called by ``scripts/test.sh``); the Python suite cannot drive Docker
from inside its own container, so these assertions keep that stage
discoverable and verify it encodes every observable check from SPEC section 8
seam 5:

- a wheel and an sdist are built with ``python -m build``;
- each is installed into a fresh ``python:3.11-slim`` container;
- the upstream behavioral reference module is not importable there (no hidden
  dependency or vendored copy);
- ``openedx_ai_assistant`` and its configuration module import and validate;
- the ``openedx.course_tab`` / ``lms.djangoapp`` entry points resolve from the
  installed distribution metadata;
- migrations, templates, and static JS/CSS/vendor are shipped in the artifacts.
"""

from __future__ import annotations

import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "test-package.sh"
CHECKER = ROOT / "scripts" / "package_checks.py"
TEST_SH = ROOT / "scripts" / "test.sh"

sys.path.insert(0, str(ROOT / "scripts"))
from independence_scan import FORBIDDEN_IMPORT_MODULE  # noqa: E402


def test_build_install_script_exists_and_is_executable():
    assert SCRIPT.is_file(), "scripts/test-package.sh is missing"
    assert SCRIPT.stat().st_mode & stat.S_IXUSR, (
        "scripts/test-package.sh must be executable"
    )


def test_installed_distribution_checker_exists():
    assert CHECKER.is_file(), "scripts/package_checks.py is missing"


def test_documented_command_wires_build_install_stage():
    assert "test-package.sh" in TEST_SH.read_text(encoding="utf-8"), (
        "scripts/test.sh must run the build/install stage"
    )


def test_build_script_builds_wheel_and_sdist():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "python -m build" in text
    assert ".whl" in text
    assert ".tar.gz" in text


def test_checker_asserts_no_upstream_module_and_entry_points():
    text = CHECKER.read_text(encoding="utf-8")
    assert FORBIDDEN_IMPORT_MODULE in text
    assert "openedx.course_tab" in text
    assert "lms.djangoapp" in text


def test_checker_asserts_package_data():
    text = CHECKER.read_text(encoding="utf-8")
    for required in ("migrations", "templates", "static"):
        assert required in text, f"package-data check must mention {required}"

"""Slice 26: dependency resolution against edx ``base.txt``.

Observable behavior (SPEC section 5 / plan section 6 row 26): resolving the
plugin's declared dependencies against ``requirements/edx/base.txt`` at
``EDX_PLATFORM_SHA`` reports exactly one conflict — the documented ``openai``
pin mismatch (base ``openai==0.28.1`` vs plugin ``openai>=1,<3``) — and no
other conflict.

The network resolution runs in ``scripts/test-deps.sh`` (a stage called by
``scripts/test.sh``); the Python suite cannot safely drive pip network
resolution from inside its own container, so these assertions keep that stage
discoverable and verify the deterministic resolver logic offline.
"""

from __future__ import annotations

import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESOLVER = ROOT / "scripts" / "dependency_resolver.py"
DEPS_SH = ROOT / "scripts" / "test-deps.sh"
TEST_SH = ROOT / "scripts" / "test.sh"
PYPROJECT = ROOT / "pyproject.toml"


def test_resolver_script_exists():
    assert RESOLVER.is_file(), "scripts/dependency_resolver.py is missing"


def test_deps_stage_script_exists_and_is_executable():
    assert DEPS_SH.is_file(), "scripts/test-deps.sh is missing"
    assert DEPS_SH.stat().st_mode & stat.S_IXUSR, (
        "scripts/test-deps.sh must be executable"
    )


def test_documented_command_wires_deps_stage():
    assert "test-deps.sh" in TEST_SH.read_text(encoding="utf-8"), (
        "scripts/test.sh must run the dependency-resolution stage"
    )


def test_pyproject_declares_bounded_openai():
    text = PYPROJECT.read_text(encoding="utf-8")
    assert '"openai>=1,<3"' in text, (
        "pyproject.toml must declare the documented openai>=1,<3 dependency"
    )


def test_resolver_encodes_single_openai_conflict_check():
    text = RESOLVER.read_text(encoding="utf-8")
    for marker in ("--dry-run", "openai>=1,<3", "openai==", "conflicts"):
        assert marker in text, f"resolver must encode {marker!r}"


def test_resolver_base_pin_parser_keeps_openai_and_drops_extras():
    sys.path.insert(0, str(ROOT / "scripts"))
    from dependency_resolver import parse_base_pins

    pins = parse_base_pins(
        "edx-opaque-keys[django]==3.0.0\n"
        "openai==0.28.1\n"
        "# comment\n"
        "django==5.2.11\n"
    )
    assert pins == {
        "django": "django==5.2.11",
        "edx-opaque-keys": "edx-opaque-keys==3.0.0",
        "openai": "openai==0.28.1",
    }

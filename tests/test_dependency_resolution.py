"""Dependency resolution against the LMS ``requirements/edx/base.txt`` (SPEC section 5).

pip resolves this distribution's runtime dependencies with every ``base.txt``
pin as a constraint (``pip install --dry-run --ignore-installed --report``).
The only allowed conflict is the documented ``openai`` one: ``base.txt`` pins
the legacy 0.28.x client while the plugin needs ``openai>=1,<3``. Together the
two resolutions prove it: with every pin, pip's conflict names only ``openai``;
with only the ``openai`` pin removed, everything resolves on the ``base.txt``
versions (pip reports one conflict at a time, so the second run is what rules
out any other conflict).

Inputs come from ``scripts/test.sh`` stage 1, which exports ``base.txt`` at
``EDX_PLATFORM_SHA`` into ``$EDX_PLATFORM_BASELINE``. Missing inputs fail the
test; they never skip it.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_DIR = Path(__file__).resolve().parent.parent
BASE_TXT = Path("requirements") / "edx" / "base.txt"
CONFLICTING_PACKAGE = "openai"


def _normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def _base_txt_lines():
    baseline = os.environ.get("EDX_PLATFORM_BASELINE")
    assert baseline, "EDX_PLATFORM_BASELINE must point at the exported edx-platform baseline"
    assert os.environ.get("EDX_PLATFORM_SHA"), "EDX_PLATFORM_SHA must name the baseline commit"
    path = Path(baseline) / BASE_TXT
    assert path.is_file(), f"baseline {BASE_TXT} not exported to {path}"
    return path.read_text().splitlines()


def _constraints(base_txt_lines, *, drop=()):
    """Turn pip-compile output into pip constraints (no extras allowed there).

    Returns ``{normalized name: constraint line}``; fails on syntax a
    constraints file cannot hold, so a changed ``base.txt`` format is noticed.
    """
    constraints = {}
    for raw_line in base_txt_lines:
        line = raw_line.split(" #", 1)[0].strip()
        if not line or line.startswith("#"):
            continue
        match = re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9._-]*)(\[[^\]]*\])?(==[^;\s]+\s*(;.*)?)", line)
        assert match, f"unsupported base.txt line for a constraints file: {raw_line!r}"
        name, _extras, pin = match.group(1), match.group(2), match.group(3)
        if _normalize(name) in drop:
            continue
        constraints[_normalize(name)] = f"{name}{pin}"
    return constraints


def _resolve(constraints, tmp_path):
    constraints_file = tmp_path / "constraints.txt"
    constraints_file.write_text("\n".join(constraints.values()) + "\n")
    report_file = tmp_path / "report.json"
    result = subprocess.run(
        [
            sys.executable, "-m", "pip", "install",
            "--dry-run", "--ignore-installed",
            "--report", str(report_file),
            "--constraint", str(constraints_file),
            str(PROJECT_DIR),
        ],
        capture_output=True,
        text=True,
        timeout=600,
    )
    return result, report_file


def _conflict_causes(pip_output):
    """The lines pip prints under ``The conflict is caused by:``."""
    match = re.search(r"The conflict is caused by:\n((?:[ \t]+\S.*\n)+)", pip_output)
    assert match, f"pip did not report a dependency conflict:\n{pip_output}"
    return [line.strip() for line in match.group(1).splitlines()]


def _cause_package(cause):
    depends = re.fullmatch(r"\S+ \S+ depends on ([A-Za-z0-9._-]+).*", cause)
    requested = re.fullmatch(r"The user requested \(constraint\) ([A-Za-z0-9._-]+).*", cause)
    match = depends or requested
    assert match, f"unrecognized pip conflict line: {cause!r}"
    return _normalize(match.group(1))


@pytest.fixture(scope="module")
def base_txt_lines():
    return _base_txt_lines()


def test_base_txt_pins_legacy_openai(base_txt_lines):
    constraints = _constraints(base_txt_lines)

    assert constraints[CONFLICTING_PACKAGE] == "openai==0.28.1"


def test_resolution_with_all_base_txt_pins_conflicts_only_on_openai(base_txt_lines, tmp_path):
    result, _report = _resolve(_constraints(base_txt_lines), tmp_path)

    assert result.returncode != 0, "openai>=1,<3 must conflict with base.txt openai==0.28.1"
    causes = _conflict_causes(result.stdout + result.stderr)
    assert {_cause_package(cause) for cause in causes} == {CONFLICTING_PACKAGE}
    assert "The user requested (constraint) openai==0.28.1" in causes


def test_resolution_without_the_openai_pin_keeps_every_other_base_txt_pin(
    base_txt_lines, tmp_path
):
    constraints = _constraints(base_txt_lines, drop={CONFLICTING_PACKAGE})

    result, report_file = _resolve(constraints, tmp_path)

    assert result.returncode == 0, result.stdout + result.stderr
    resolved = {
        _normalize(item["metadata"]["name"]): item["metadata"]["version"]
        for item in json.loads(report_file.read_text())["install"]
    }
    # Direct dependencies land on the exact base.txt pins (recorded in IMPLEMENTATION_PLAN.md).
    assert resolved["openedx-ai-assistant"] == "0.1.0"
    assert resolved["django"] == "5.2.11"
    assert resolved["edx-opaque-keys"] == "3.0.0"
    assert resolved["web-fragments"] == "3.1.0"
    assert resolved["markdown"] == "3.9"
    assert resolved["nh3"] == "0.3.1"
    assert 1 <= int(resolved[CONFLICTING_PACKAGE].split(".")[0]) < 3
    mismatched = {
        name: (version, constraints[name])
        for name, version in resolved.items()
        if name in constraints and constraints[name].split(";")[0].split("==")[1].strip() != version
    }
    assert mismatched == {}

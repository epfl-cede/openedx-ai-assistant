#!/usr/bin/env python3
"""Dependency-resolution check for ``openedx-ai-assistant``.

SPEC section 5 / plan section 6 row 26: the plugin may declare no dependency
that conflicts with ``requirements/edx/base.txt`` at ``EDX_PLATFORM_SHA``,
with one documented exception — ``base.txt`` pins the legacy
``openai==0.28.1`` while the plugin needs ``openai>=1,<3``.

The check proves "only ``openai`` conflicts" with two pip dry-runs inside the
container:

1. Replace the plugin's ``openai>=1,<3`` requirement with the base pin
   (e.g. ``openai==0.28.1``) and resolve against the base pins. This run must
   succeed, proving every other declared dependency is compatible with
   ``base.txt``.
2. Resolve the plugin's real declared dependencies against the base pins. This
   run must fail, and its output must name ``openai``, proving the single
   remaining incompatibility is the documented ``openai`` pin mismatch.

The base pins arrive as a ``--base-txt`` file already extracted by
``scripts/test-deps.sh`` with
``git -C ~/src/edx-platform show ${EDX_PLATFORM_SHA}:requirements/edx/base.txt``,
so this script needs no git and no edx-platform checkout.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Sequence
from pathlib import Path

OPENAI_SPEC = "openai>=1,<3"

# base.txt is pip-compile output: ``name==version`` lines plus comments. The
# resolver only needs the version pins, so extras (``[django]``) and markers
# are dropped here (pip constraints files reject extras).
_BASE_PIN_RE = re.compile(
    r"^(?P<name>[A-Za-z0-9_.-]+)(?:\[[^\]]*\])?\s*(?P<spec>==[^;\s]+)"
)

_REQUIREMENT_NAME_RE = re.compile(r"[<>=!~\[;\s]")


def load_project_dependencies(project_root: Path) -> list[str]:
    """Return ``project.dependencies`` from ``pyproject.toml``."""
    data = tomllib.loads((project_root / "pyproject.toml").read_text(encoding="utf-8"))
    return list(data["project"]["dependencies"])


def parse_base_pins(text: str) -> dict[str, str]:
    """Parse base.txt into ``{lowercase_name: "name==version"}`` pins.

    Extras and anything after a version specifier are dropped, so a base line
    such as ``edx-opaque-keys[django]==3.0.0`` becomes the
    ``edx-opaque-keys==3.0.0`` pin.
    """
    pins: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = _BASE_PIN_RE.match(line)
        if match:
            name = match.group("name")
            pins[name.lower()] = f"{name}{match.group('spec')}"
    return pins


def _requirement_name(requirement: str) -> str:
    """Return the distribution name from a PEP 508 requirement string."""
    return _REQUIREMENT_NAME_RE.split(requirement, maxsplit=1)[0].lower()


def find_openai_spec(dependencies: Sequence[str]) -> str:
    """Return the declared ``openai`` requirement, if any."""
    for dependency in dependencies:
        if _requirement_name(dependency) == "openai":
            return dependency
    raise SystemExit(
        "pyproject.toml must declare the openai dependency "
        f"({OPENAI_SPEC!r})"
    )


def _with_openai_pinned(dependencies: Sequence[str], pin: str) -> list[str]:
    """Replace the openai requirement with a base pin (for the relaxed run)."""
    return [
        pin if _requirement_name(dependency) == "openai" else dependency
        for dependency in dependencies
    ]


def _run_pip(dependencies: Sequence[str], constraints: Path, cwd: Path):
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--dry-run",
            "--ignore-installed",
            "--disable-pip-version-check",
            "-c",
            str(constraints),
            *dependencies,
        ],
        cwd=cwd,
        capture_output=True,
        text=True,
    )


def _write_constraints(base_text: str) -> Path:
    """Write a pip-compatible constraints file from base.txt pins."""
    pins = parse_base_pins(base_text)
    handle = tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    )
    with handle:
        handle.write("\n".join(sorted(pins.values())))
        handle.write("\n")
    return Path(handle.name)


def build_report(
    edx_platform_sha: str,
    dependencies: list[str],
    openai_declared: str,
    openai_base_pin: str,
    other_dependencies_resolve: bool,
    openai_conflict_detected: bool,
) -> dict:
    """Return the deterministic, machine-readable resolution report."""
    return {
        "schema": "openedx-ai-assistant.dependency-resolution",
        "edx_platform_sha": edx_platform_sha,
        "base_requirements_path": "requirements/edx/base.txt",
        "openai_declared": openai_declared,
        "openai_base_pin": openai_base_pin,
        "plugin_dependencies": list(dependencies),
        "proof": {
            "other_dependencies_resolve_with_base_pins": other_dependencies_resolve,
            "openai_conflict_detected": openai_conflict_detected,
            "conflicts": ["openai"]
            if (other_dependencies_resolve and openai_conflict_detected)
            else [],
        },
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-txt", type=Path, required=True)
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument(
        "--project-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )
    args = parser.parse_args(argv)

    root = args.project_root
    dependencies = load_project_dependencies(root)
    openai_declared = find_openai_spec(dependencies)
    if openai_declared != OPENAI_SPEC:
        print(
            f"ERROR: openai must be declared as {OPENAI_SPEC!r}; "
            f"found {openai_declared!r}",
            file=sys.stderr,
        )
        return 1

    base_text = args.base_txt.read_text(encoding="utf-8")
    pins = parse_base_pins(base_text)
    openai_base_pin = pins.get("openai")
    if not openai_base_pin:
        print("ERROR: base.txt does not pin openai", file=sys.stderr)
        return 1

    constraints = _write_constraints(base_text)
    try:
        relaxed = _run_pip(
            _with_openai_pinned(dependencies, openai_base_pin),
            constraints,
            root,
        )
        real = _run_pip(dependencies, constraints, root)
    finally:
        constraints.unlink(missing_ok=True)

    other_dependencies_resolve = relaxed.returncode == 0
    openai_conflict_detected = (
        real.returncode != 0 and "openai" in (real.stdout + real.stderr).lower()
    )

    report = build_report(
        edx_platform_sha=os.environ.get("EDX_PLATFORM_SHA", ""),
        dependencies=dependencies,
        openai_declared=openai_declared,
        openai_base_pin=openai_base_pin,
        other_dependencies_resolve=other_dependencies_resolve,
        openai_conflict_detected=openai_conflict_detected,
    )

    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )

    print(json.dumps(report, indent=2))

    if not other_dependencies_resolve:
        print(
            "ERROR: plugin dependencies other than openai do not resolve "
            "against base.txt:\n"
            + relaxed.stdout
            + relaxed.stderr,
            file=sys.stderr,
        )
        return 1
    if not openai_conflict_detected:
        print(
            "ERROR: expected the real openai requirement to conflict with "
            "base.txt, but no openai conflict was detected:\n"
            + real.stdout
            + real.stderr,
            file=sys.stderr,
        )
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

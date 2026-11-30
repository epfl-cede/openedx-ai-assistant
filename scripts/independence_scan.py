#!/usr/bin/env python3
"""Independence scan for the ``openedx-ai-assistant`` plugin.

Deterministic, stdlib-only scan of this repository's shipped source, test
source, and packaging metadata (SPEC section 8 seam 5 / plan section 6 row
25). It fails on any forbidden reference to the behavioral reference
implementation or any copied/vendored resolver module, and exits 0 only when
the whole scanned surface is clean.

Scope (relative to the repository root):

- ``openedx_ai_assistant/`` — shipped Python modules, migrations, templates,
  and static JS/CSS/vendor assets;
- ``tests/`` and ``tests_dom/`` — test source, excluding the pinned baseline
  ``fixtures/`` directories and Python bytecode caches;
- ``pyproject.toml`` — distribution metadata (dependencies and entry points).

Checks:

1. No scanned code/metadata file contains any case-insensitive occurrence of
   the upstream reference word forms (the ``chatgpt``/``xblock`` tokens),
   which covers import statements, dependency strings, comments, and doc
   strings. Such prose belongs only in user-facing docs such as the README,
   which is intentionally outside this scan.
2. No scanned file is named ``ai_endpoint.py`` (or lives under a path
   component named ``ai_endpoint``).
3. No scanned file carries the distinctive resolver symbols from the
   reference ``ai_endpoint.py`` (function signatures and module constants),
   i.e. no vendored or copied resolver text.

The scan deliberately lives under ``scripts/`` (outside the scanned surface)
so its own pattern literals are not false positives.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SHIPPED_DIR = ROOT / "openedx_ai_assistant"
TEST_DIRS = (ROOT / "tests", ROOT / "tests_dom")
METADATA_FILES = (ROOT / "pyproject.toml",)

EXCLUDED_DIR_NAMES = {"__pycache__", ".pytest_cache", "fixtures", ".git"}

# The upstream reference module name and distribution spellings.
FORBIDDEN_IMPORT_MODULE = "chatgptxblock"
FORBIDDEN_DEP_TOKENS = ("chatgptxblock", "chatgpt-xblock", "chatgpt_xblock")

# Case-insensitive word tokens. In code and metadata, *any* occurrence of
# these is forbidden (SPEC section 3: the only allowed references live in
# user-facing prose docs such as the README).
FORBIDDEN_PROSE_TOKENS = ("chatgpt", "xblock")

# Distinctive identifiers from the reference resolver (``ai_endpoint.py``).
# Their presence in shipped/test source proves a copied or vendored resolver.
REFERENCE_RESOLVER_MARKERS = (
    "def resolve_endpoint(",
    "def get_course_ai_settings(",
    "def get_course_block(",
    "def _clean_key(",
    "AI_SETTINGS_KEY",
    "UNCONFIGURED_ERROR",
)

FORBIDDEN_TOKEN_RE = re.compile(
    "|".join(
        re.escape(token)
        for token in (*FORBIDDEN_PROSE_TOKENS, *FORBIDDEN_DEP_TOKENS)
    ),
    re.IGNORECASE,
)


def _read_text(path: Path) -> str | None:
    """Return UTF-8 text, or ``None`` for binary/absent files (skipped)."""
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None


def _iter_scan_files():
    seen = set()
    paths = [*METADATA_FILES]
    for directory in (SHIPPED_DIR, *TEST_DIRS):
        if directory.is_dir():
            paths.extend(directory.rglob("*"))

    for path in paths:
        if not path.is_file():
            continue
        try:
            rel = path.relative_to(ROOT)
        except ValueError:
            continue
        if any(part in EXCLUDED_DIR_NAMES for part in rel.parts):
            continue
        if rel in seen:
            continue
        seen.add(rel)
        yield rel


def scan(root: Path = ROOT) -> tuple[int, list[str]]:
    """Return ``(files_scanned, findings)`` for the current tree."""
    findings: list[str] = []
    files_scanned = 0

    for rel in _iter_scan_files():
        full = root / rel

        # A copied/vendored resolver module never ships under this name.
        if rel.name == "ai_endpoint.py" or "ai_endpoint" in rel.parts:
            findings.append(f"copied resolver module: {rel}")
            continue

        text = _read_text(full)
        if text is None:
            continue
        files_scanned += 1

        for lineno, line in enumerate(text.splitlines(), start=1):
            if FORBIDDEN_TOKEN_RE.search(line):
                findings.append(f"forbidden reference: {rel}:{lineno}")
            for marker in REFERENCE_RESOLVER_MARKERS:
                if marker in line:
                    findings.append(
                        f"vendored resolver text: {rel}:{lineno} ({marker!r})"
                    )

    return files_scanned, findings


def main(argv: list[str] | None = None) -> int:
    files_scanned, findings = scan()
    if findings:
        for finding in findings:
            print(f"independence scan FAIL: {finding}", file=sys.stderr)
        print(
            f"independence scan: {len(findings)} forbidden finding(s) "
            f"across {files_scanned} scanned file(s)",
            file=sys.stderr,
        )
        return 1

    print(
        f"independence scan OK: {files_scanned} scanned file(s), "
        "no forbidden references"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Security scan for the ``openedx-ai-assistant`` plugin.

Deterministic, stdlib-only scan of this repository's shipped distribution
surface and committed test output (SPEC section 10 / plan section 6 row 27).
It fails on any secret marker, real-looking API key, credentialed URL, or
hardcoded provider base URL, and exits 0 only when the whole scanned surface
is clean.

Scope (relative to the repository root):

- ``openedx_ai_assistant/`` — shipped Python modules, migrations, templates,
  and static JS/CSS/vendor assets;
- ``artifacts/`` — committed test output (TDD red logs and machine-readable
  reports); binary screenshots are skipped;
- ``pyproject.toml`` — distribution metadata.

The scan deliberately lives under ``scripts/`` (outside the scanned surface)
so its own pattern literals are not self-referential, and it excludes the test
source under ``tests/`` / ``tests_dom/`` because those files intentionally
contain sentinel fixtures. Reserved ``*.example.com`` hosts and the documented
placeholder key are not "real-looking" and are ignored.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]

SHIPPED_DIR = ROOT / "openedx_ai_assistant"
ARTIFACTS_DIR = ROOT / "artifacts"
METADATA_FILES = (ROOT / "pyproject.toml",)

EXCLUDED_DIR_NAMES = {"__pycache__", ".pytest_cache", ".git"}

# Real OpenAI-style keys carry a long random suffix. Short test fixtures such
# as ``sk-course-key`` fall below the threshold and are therefore not flagged.
OPENAI_KEY_RE = re.compile(r"\bsk(?:-proj)?-[A-Za-z0-9_-]{20,}\b")

# A secret keyword assigned a long quoted value (16+ chars).
SECRET_ASSIGNMENT_RE = re.compile(
    r"\b(?:api[_-]?key|secret|token|password|access[_-]?key)\b"
    r"[\"']?\s*[:=]\s*[\"'][^\"'\n]{16,}[\"']",
    re.IGNORECASE,
)

# Credentialed URLs (``scheme://user:pass@host``).
CREDENTIALED_URL_RE = re.compile(r"\bhttps?://[^\s/\"'<>]+:[^\s/\"'<>]+@")

# Hardcoded provider base URLs assigned to a base/provider URL key.
BASE_URL_ASSIGNMENT_RE = re.compile(
    r"\b(?:base[_-]?url|api[_-]?base|provider[_-]?url)\b"
    r"[\"']?\s*[:=]\s*[\"'](https?://[^\"'\n]+)[\"']",
    re.IGNORECASE,
)

PLACEHOLDER_API_KEY = "your-openai-api-key-here"

RESERVED_EXAMPLE_HOST_RE = re.compile(
    r"(^|\.)example\.(com|org|net)$|^example$", re.IGNORECASE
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
    for directory in (SHIPPED_DIR, ARTIFACTS_DIR):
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


def _is_reserved_example_url(url: str) -> bool:
    """Return ``True`` when ``url`` uses an IANA-reserved example host."""
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    return bool(RESERVED_EXAMPLE_HOST_RE.search(host))


def scan(root: Path = ROOT) -> tuple[int, list[str]]:
    """Return ``(files_scanned, findings)`` for the current tree."""
    findings: list[str] = []
    files_scanned = 0

    for rel in _iter_scan_files():
        text = _read_text(root / rel)
        if text is None:
            continue
        files_scanned += 1

        for lineno, line in enumerate(text.splitlines(), start=1):
            for match in OPENAI_KEY_RE.finditer(line):
                findings.append(
                    f"real-looking API key: {rel}:{lineno}: {match.group(0)!r}"
                )

            for match in SECRET_ASSIGNMENT_RE.finditer(line):
                if PLACEHOLDER_API_KEY in match.group(0):
                    continue
                findings.append(f"long secret assignment: {rel}:{lineno}")

            for match in CREDENTIALED_URL_RE.finditer(line):
                findings.append(
                    f"credentialed URL: {rel}:{lineno}: {match.group(0)!r}"
                )

            for match in BASE_URL_ASSIGNMENT_RE.finditer(line):
                url = match.group(1)
                if _is_reserved_example_url(url):
                    continue
                findings.append(f"hardcoded provider URL: {rel}:{lineno}: {url!r}")

    return files_scanned, findings


def main(argv: list[str] | None = None) -> int:
    files_scanned, findings = scan()
    if findings:
        for finding in findings:
            print(f"security scan FAIL: {finding}", file=sys.stderr)
        print(
            f"security scan: {len(findings)} secret finding(s) "
            f"across {files_scanned} scanned file(s)",
            file=sys.stderr,
        )
        return 1

    print(
        f"security scan OK: {files_scanned} scanned file(s), "
        "no secret findings"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

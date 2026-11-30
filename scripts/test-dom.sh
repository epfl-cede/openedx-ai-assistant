#!/usr/bin/env bash
# DOM suite: real shipped HTML/JS/CSS against a mocked HTTP layer, run in
# Playwright Chromium (SPEC section 8 seam 4 / plan section 7.1).
set -euo pipefail

cd "$(dirname "$0")/.."

IMAGE="mcr.microsoft.com/playwright/python:v1.49.1-noble"

docker run --rm \
  -v "$(pwd)":/workspace \
  -w /workspace \
  "${IMAGE}" \
  bash -c 'python -m pip install --no-cache-dir -e ".[dom]" && python -m pytest -W ignore::pytest.PytestConfigWarning tests_dom'

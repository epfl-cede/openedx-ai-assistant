#!/usr/bin/env bash
# Single documented test command: reproduces the whole suite from a clean
# checkout using public Docker images (SPEC section 8 / plan section 7.1).
#
#   Python suite -> python:3.11-slim
#   DOM suite    -> mcr.microsoft.com/playwright/python (Chromium)
set -euo pipefail

cd "$(dirname "$0")/.."

# Recorded edx-platform baseline pin (SPEC section 1). The signature test
# receives it explicitly so CI can never silently re-pin against a different
# checkout.
EDX_PLATFORM_SHA=${EDX_PLATFORM_SHA:-83d5f8ad8406100c592860326a9b41d0d1ab5933}

echo "==> Python suite (python:3.11-slim)"
docker run --rm \
  -e EDX_PLATFORM_SHA="${EDX_PLATFORM_SHA}" \
  -v "$(pwd)":/workspace \
  -w /workspace \
  python:3.11-slim \
  bash -c 'python -m pip install --no-cache-dir -e ".[test]" && python scripts/independence_scan.py && python scripts/security_scan.py && python -m pytest'

echo "==> Dependency resolution vs requirements/edx/base.txt (python:3.11-slim)"
./scripts/test-deps.sh

echo "==> Packaging build + fresh install (python:3.11-slim)"
./scripts/test-package.sh

echo "==> DOM suite (mcr.microsoft.com/playwright/python)"
./scripts/test-dom.sh

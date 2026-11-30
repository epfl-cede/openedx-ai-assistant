#!/usr/bin/env bash
# Single documented test command: reproduces the whole suite from a clean
# checkout using the public python:3.11-slim image (SPEC section 8 / plan §7.1).
set -euo pipefail

cd "$(dirname "$0")/.."

# Recorded edx-platform baseline pin (SPEC section 1). The signature test
# receives it explicitly so CI can never silently re-pin against a different
# checkout.
EDX_PLATFORM_SHA=${EDX_PLATFORM_SHA:-83d5f8ad8406100c592860326a9b41d0d1ab5933}

docker run --rm \
  -e EDX_PLATFORM_SHA="${EDX_PLATFORM_SHA}" \
  -v "$(pwd)":/workspace \
  -w /workspace \
  python:3.11-slim \
  bash -c 'python -m pip install --no-cache-dir -e ".[test]" && python -m pytest'

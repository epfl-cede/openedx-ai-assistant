#!/usr/bin/env bash
# Single documented test command: reproduces the whole suite from a clean
# checkout using the public python:3.11-slim image (SPEC section 8 / plan §7.1).
set -euo pipefail

cd "$(dirname "$0")/.."

docker run --rm \
  -v "$(pwd)":/workspace \
  -w /workspace \
  python:3.11-slim \
  bash -c 'python -m pip install --no-cache-dir -e ".[test]" && python -m pytest'

#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
EDX_PLATFORM_SOURCE=${EDX_PLATFORM_SOURCE:-"$HOME/src/edx-platform"}
EDX_PLATFORM_SHA=${EDX_PLATFORM_SHA:-83d5f8ad8406100c592860326a9b41d0d1ab5933}
PYTHON_IMAGE=${PYTHON_IMAGE:-python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34}
PLAYWRIGHT_IMAGE=${PLAYWRIGHT_IMAGE:-mcr.microsoft.com/playwright/python:v1.51.0-noble@sha256:885e4d785085ec83d4dbfcd36c0870e076d926fc76bd52c7e424545782e98e73}

"$ROOT/scripts/test-distribution.sh"

docker run --rm \
  -v "$ROOT:/workspace" \
  -v "$EDX_PLATFORM_SOURCE:/edx-platform:ro" \
  -w /workspace \
  -e EDX_PLATFORM_SHA="$EDX_PLATFORM_SHA" \
  "$PYTHON_IMAGE" \
  sh -ec 'apt-get update && apt-get install -y --no-install-recommends git && git config --global --add safe.directory /edx-platform && python -m pip install -e ".[test]" && python -m pytest -q tests --ignore=tests/browser --ignore=tests/test_distribution.py'

docker run --rm \
  -v "$ROOT:/workspace" \
  -w /workspace \
  "$PLAYWRIGHT_IMAGE" \
  sh -ec 'python -m pip install --ignore-requires-python -e ".[test]" playwright==1.51.0 && python -m pytest -q tests/browser'

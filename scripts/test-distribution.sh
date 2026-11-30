#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
EDX_PLATFORM_SOURCE=${EDX_PLATFORM_SOURCE:-"$HOME/src/edx-platform"}
EDX_PLATFORM_SHA=${EDX_PLATFORM_SHA:-83d5f8ad8406100c592860326a9b41d0d1ab5933}
PYTHON_IMAGE=${PYTHON_IMAGE:-python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34}
ARTIFACTS=$(mktemp -d)
trap 'rm -rf "$ARTIFACTS"' EXIT HUP INT TERM

docker run --rm \
  -v "$ROOT:/workspace" \
  -v "$EDX_PLATFORM_SOURCE:/edx-platform:ro" \
  -v "$ARTIFACTS:/dist" \
  -w /workspace \
  -e EDX_PLATFORM_SHA="$EDX_PLATFORM_SHA" \
  "$PYTHON_IMAGE" \
  sh -ec 'apt-get update && apt-get install -y --no-install-recommends git pkg-config libmariadb-dev && git config --global --add safe.directory /edx-platform && python -m pip install -e ".[test]" build && python -m pytest -q tests/test_distribution.py && python -m build --outdir /dist && python -c "from importlib.metadata import version; print(\"Verified Django \" + version(\"Django\") + \", openai \" + version(\"openai\"))"'

docker run --rm \
  -v "$ARTIFACTS:/dist:ro" \
  -v "$ROOT/scripts:/scripts:ro" \
  -w /tmp \
  "$PYTHON_IMAGE" \
  sh -ec 'python -m pip install /dist/*.whl && python /scripts/verify_installed.py'

docker run --rm \
  -v "$ARTIFACTS:/dist:ro" \
  -v "$ROOT/scripts:/scripts:ro" \
  -w /tmp \
  "$PYTHON_IMAGE" \
  sh -ec 'python -m pip install /dist/*.tar.gz && python /scripts/verify_installed.py'

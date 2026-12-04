#!/bin/sh
set -eu

ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
EDX_PLATFORM_SOURCE=${EDX_PLATFORM_SOURCE:-"$HOME/src/edx-platform"}
EDX_PLATFORM_SHA=${EDX_PLATFORM_SHA:-83d5f8ad8406100c592860326a9b41d0d1ab5933}
UV_IMAGE=${UV_IMAGE:-ghcr.io/astral-sh/uv:python3.11-bookworm-slim@sha256:4f5d923c9dcea037f57bda425dd209f3ec643da2f0b74227f68d09dab0b3bb36}
ARTIFACTS=$(mktemp -d)
trap 'rm -rf "$ARTIFACTS"' EXIT HUP INT TERM

docker run --rm \
  --entrypoint sh \
  -v "$ROOT:/workspace" \
  -v "$EDX_PLATFORM_SOURCE:/edx-platform:ro" \
  -v "$ARTIFACTS:/dist" \
  -w /workspace \
  -e EDX_PLATFORM_SHA="$EDX_PLATFORM_SHA" \
  -e UV_PROJECT_ENVIRONMENT=/tmp/openedx-ai-assistant-venv \
  -e UV_CACHE_DIR=/tmp/uv-cache \
  "$UV_IMAGE" \
  -ec 'apt-get update && apt-get install -y --no-install-recommends git pkg-config libmariadb-dev && git config --global --add safe.directory /edx-platform && uv sync --frozen --extra test && uv run --frozen --no-sync pytest -q tests/test_distribution.py && uv build --out-dir /dist && uv run --frozen --no-sync python -c "from importlib.metadata import version; print(\"Verified Django \" + version(\"Django\") + \", openai \" + version(\"openai\"))"'

docker run --rm \
  --entrypoint sh \
  -v "$ARTIFACTS:/dist:ro" \
  -v "$ROOT/scripts:/scripts:ro" \
  -w /tmp \
  -e UV_CACHE_DIR=/tmp/uv-cache \
  "$UV_IMAGE" \
  -ec 'uv venv /tmp/openedx-ai-assistant-venv && uv pip install --python /tmp/openedx-ai-assistant-venv/bin/python /dist/*.whl && /tmp/openedx-ai-assistant-venv/bin/python /scripts/verify_installed.py'

docker run --rm \
  --entrypoint sh \
  -v "$ARTIFACTS:/dist:ro" \
  -v "$ROOT/scripts:/scripts:ro" \
  -w /tmp \
  -e UV_CACHE_DIR=/tmp/uv-cache \
  "$UV_IMAGE" \
  -ec 'uv venv /tmp/openedx-ai-assistant-venv && uv pip install --python /tmp/openedx-ai-assistant-venv/bin/python /dist/*.tar.gz && /tmp/openedx-ai-assistant-venv/bin/python /scripts/verify_installed.py'

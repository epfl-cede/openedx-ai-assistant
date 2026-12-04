#!/bin/sh
set -eu

ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
EDX_PLATFORM_SOURCE=${EDX_PLATFORM_SOURCE:-"$HOME/src/edx-platform"}
EDX_PLATFORM_SHA=${EDX_PLATFORM_SHA:-83d5f8ad8406100c592860326a9b41d0d1ab5933}
UV_IMAGE=${UV_IMAGE:-ghcr.io/astral-sh/uv:python3.11-bookworm-slim@sha256:4f5d923c9dcea037f57bda425dd209f3ec643da2f0b74227f68d09dab0b3bb36}
PLAYWRIGHT_IMAGE=${PLAYWRIGHT_IMAGE:-mcr.microsoft.com/playwright/python:v1.51.0-noble@sha256:885e4d785085ec83d4dbfcd36c0870e076d926fc76bd52c7e424545782e98e73}

"$ROOT/scripts/test-distribution.sh"

docker run --rm \
  --entrypoint sh \
  -v "$ROOT:/workspace" \
  -v "$EDX_PLATFORM_SOURCE:/edx-platform:ro" \
  -w /workspace \
  -e EDX_PLATFORM_SHA="$EDX_PLATFORM_SHA" \
  -e UV_PROJECT_ENVIRONMENT=/tmp/openedx-ai-assistant-venv \
  -e UV_CACHE_DIR=/tmp/uv-cache \
  "$UV_IMAGE" \
  -ec 'apt-get update && apt-get install -y --no-install-recommends git && git config --global --add safe.directory /edx-platform && uv sync --frozen --extra test && uv run --frozen --no-sync pytest -q tests --ignore=tests/browser --ignore=tests/test_distribution.py && uv run --frozen --no-sync python manage.py makemigrations openedx_ai_assistant --check --dry-run'

docker run --rm \
  -v "$ROOT:/workspace" \
  -w /workspace \
  "$PLAYWRIGHT_IMAGE" \
  sh -ec 'python -m pip install uv==0.9.30 && uv venv /tmp/openedx-ai-assistant-venv && uv pip install --python /tmp/openedx-ai-assistant-venv/bin/python -e ".[test]" playwright==1.51.0 && /tmp/openedx-ai-assistant-venv/bin/python -m pytest -q tests/browser'

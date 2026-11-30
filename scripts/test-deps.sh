#!/usr/bin/env bash
# Dependency-resolution stage (SPEC section 5 / plan section 6 row 26):
#
#   1. Extract requirements/edx/base.txt at EDX_PLATFORM_SHA with
#      `git -C ~/src/edx-platform show <sha>:requirements/edx/base.txt`.
#   2. Resolve the plugin's declared dependencies against those base pins in a
#      public python:3.11-slim container via `pip install --dry-run`.
#   3. Assert the only conflict is the documented openai pin mismatch.
#
# The edx-platform checkout is read-only and is used only to read the pinned
# baseline file; it is never mounted into the project's test/import paths.
set -euo pipefail

cd "$(dirname "$0")/.."

# Recorded edx-platform baseline pin (AGENT_HANDOFF.md). Matches scripts/test.sh.
EDX_PLATFORM_SHA=${EDX_PLATFORM_SHA:-83d5f8ad8406100c592860326a9b41d0d1ab5933}
EDX_PLATFORM_SOURCE=${EDX_PLATFORM_SOURCE:-"$HOME/src/edx-platform"}
BASE_TXT_RELPATH="requirements/edx/base.txt"

if [[ ! -d "${EDX_PLATFORM_SOURCE}/.git" ]]; then
  echo "ERROR: edx-platform checkout not found at ${EDX_PLATFORM_SOURCE}" >&2
  exit 1
fi

BASE_TXT_TMP="$(mktemp)"
trap 'rm -f "${BASE_TXT_TMP}"' EXIT

git -C "${EDX_PLATFORM_SOURCE}" show \
  "${EDX_PLATFORM_SHA}:${BASE_TXT_RELPATH}" > "${BASE_TXT_TMP}"

docker run --rm \
  -e EDX_PLATFORM_SHA="${EDX_PLATFORM_SHA}" \
  -v "$(pwd)":/workspace \
  -v "${BASE_TXT_TMP}":/base.txt:ro \
  -w /workspace \
  python:3.11-slim \
  bash -c 'python scripts/dependency_resolver.py --base-txt /base.txt --report /workspace/artifacts/dependency-resolution.json'

echo "==> Dependency resolution checks passed"

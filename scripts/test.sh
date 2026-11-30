#!/usr/bin/env bash
# The single documented test command for openedx-ai-assistant.
#
# Runs every test stage in Docker using public images only (SPEC section 8).
# Exits non-zero if any stage fails. Logs and JUnit XML go to artifacts/test/.
#
# Usage: scripts/test.sh [extra pytest args]
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_IMAGE="python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34"
RESULTS_DIR="${REPO_DIR}/artifacts/test"

mkdir -p "${RESULTS_DIR}" "${REPO_DIR}/.cache/pip"

run_python_suite() {
    echo "== stage: python suite (${PYTHON_IMAGE})"
    docker run --rm \
        --user "$(id -u):$(id -g)" \
        --env HOME=/tmp \
        --env PIP_CACHE_DIR=/workspace/.cache/pip \
        --env PIP_DISABLE_PIP_VERSION_CHECK=1 \
        --env PYTHONDONTWRITEBYTECODE=1 \
        --volume "${REPO_DIR}:/workspace" \
        --workdir /workspace \
        "${PYTHON_IMAGE}" \
        bash -c '
            set -euo pipefail
            python -m venv /tmp/venv
            /tmp/venv/bin/pip install --quiet --editable "/workspace[test]"
            /tmp/venv/bin/python -m pytest -p no:cacheprovider \
                --junitxml=artifacts/test/python-junit.xml "$@"
        ' bash "$@" 2>&1 | tee "${RESULTS_DIR}/python.log"
    return "${PIPESTATUS[0]}"
}

run_python_suite "$@"

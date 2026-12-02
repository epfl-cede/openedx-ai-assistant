#!/usr/bin/env bash
# The single documented test command for openedx-ai-assistant.
#
# Runs every test stage in Docker using public images only (SPEC section 8).
# Exits non-zero if any stage fails. Logs and JUnit XML go to artifacts/test/.
#
# Usage: scripts/test.sh [extra pytest args]
#
# Environment:
#   EDX_PLATFORM_DIR  read-only edx-platform checkout (default ~/src/edx-platform)
#   EDX_PLATFORM_SHA  platform baseline commit (default: the run's recorded SHA)
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_IMAGE="python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34"
PLAYWRIGHT_IMAGE="mcr.microsoft.com/playwright/python:v1.58.0-noble@sha256:678457c4c323b981d8b4befc57b95366bb1bb6aa30057b1269f6b171e8d9975a"
RESULTS_DIR="${REPO_DIR}/artifacts/test"
EDX_PLATFORM_DIR="${EDX_PLATFORM_DIR:-${HOME}/src/edx-platform}"
EDX_PLATFORM_SHA="${EDX_PLATFORM_SHA:-83d5f8ad8406100c592860326a9b41d0d1ab5933}"
BASELINE_DIR="${REPO_DIR}/.baseline/${EDX_PLATFORM_SHA}"

# edx-platform files the tests read, exported at EDX_PLATFORM_SHA (never put on sys.path).
BASELINE_FILES=(
    requirements/edx/base.txt
    # tests/test_lms_signatures.py: symbols wrapped by openedx_ai_assistant/lms.py ...
    lms/djangoapps/courseware/tabs.py
    xmodule/tabs.py
    xmodule/modulestore/django.py
    xmodule/modulestore/mixed.py
    xmodule/modulestore/exceptions.py
    lms/envs/common.py
    # ... helpers copied into tests/fake_lms.py ...
    lms/djangoapps/courseware/access.py
    common/djangoapps/student/models/__init__.py
    common/djangoapps/student/models/course_enrollment.py
    # ... and platform contracts relied on without a wrapper.
    lms/urls.py
    lms/djangoapps/courseware/views/views.py
    xmodule/course_block.py
    xmodule/course_metadata_utils.py
    # The Learning MFE builds the tab list from a CourseOverview, not the course block.
    lms/djangoapps/course_home_api/course_metadata/views.py
    lms/djangoapps/course_api/api.py
    openedx/core/djangoapps/content/course_overviews/models.py
    xmodule/modulestore/inheritance.py
    openedx/core/djangoapps/plugins/constants.py
    openedx/envs/common.py
    # tests/dom/test_legacy_requirejs.py: loaded after require.js on legacy LMS pages.
    common/static/js/RequireJS-namespace-undefine.js
)

mkdir -p "${RESULTS_DIR}" "${REPO_DIR}/.cache/pip"

export_baseline() {
    echo "== stage: baseline export (edx-platform ${EDX_PLATFORM_SHA})"
    rm -rf "${BASELINE_DIR}"
    local path
    for path in "${BASELINE_FILES[@]}"; do
        mkdir -p "${BASELINE_DIR}/$(dirname "${path}")"
        git -C "${EDX_PLATFORM_DIR}" show "${EDX_PLATFORM_SHA}:${path}" > "${BASELINE_DIR}/${path}"
    done
}

run_python_suite() {
    echo "== stage: python suite (${PYTHON_IMAGE})"
    docker run --rm \
        --user "$(id -u):$(id -g)" \
        --env HOME=/tmp \
        --env PIP_CACHE_DIR=/workspace/.cache/pip \
        --env PIP_DISABLE_PIP_VERSION_CHECK=1 \
        --env PYTHONDONTWRITEBYTECODE=1 \
        --env EDX_PLATFORM_BASELINE=/baseline \
        --env EDX_PLATFORM_SHA="${EDX_PLATFORM_SHA}" \
        --volume "${REPO_DIR}:/workspace" \
        --volume "${BASELINE_DIR}:/baseline:ro" \
        --workdir /workspace \
        "${PYTHON_IMAGE}" \
        bash -c '
            set -euo pipefail
            python -m venv /tmp/venv
            /tmp/venv/bin/pip install --quiet --editable "/workspace[test]"
            /tmp/venv/bin/python -m pytest -p no:cacheprovider \
                --ignore=tests/dom --ignore=tests/install \
                --junitxml=artifacts/test/python-junit.xml "$@"
        ' bash "$@" 2>&1 | tee "${RESULTS_DIR}/python.log"
    return "${PIPESTATUS[0]}"
}

# Builds the wheel and sdist from a clean export of the checkout (tracked and
# untracked, non-ignored files: no egg-info, caches or .baseline), then installs
# each artifact into a fresh container that mounts only dist/, tests/install/ and
# tests/test_configuration.py (never the source package or chatgpt-xblock).
run_dist_suite() {
    echo "== stage: distribution + independence (${PYTHON_IMAGE})"
    local source_dir artifact kind status=0
    source_dir="$(mktemp -d)"
    git -C "${REPO_DIR}" ls-files -z --cached --others --exclude-standard \
        | (cd "${REPO_DIR}" && xargs -0 sh -c 'for f; do [ -e "$f" ] && printf "%s\0" "$f"; done' sh) \
        | (cd "${REPO_DIR}" && tar --null --files-from=- -cf -) \
        | tar -C "${source_dir}" -xf -
    rm -rf "${REPO_DIR}/dist"
    mkdir -p "${REPO_DIR}/dist"
    docker run --rm \
        --user "$(id -u):$(id -g)" \
        --env HOME=/tmp \
        --env PIP_CACHE_DIR=/pip-cache \
        --env PIP_DISABLE_PIP_VERSION_CHECK=1 \
        --env PYTHONDONTWRITEBYTECODE=1 \
        --volume "${source_dir}:/src" \
        --volume "${REPO_DIR}/dist:/dist" \
        --volume "${REPO_DIR}/.cache/pip:/pip-cache" \
        --workdir /src \
        "${PYTHON_IMAGE}" \
        bash -c '
            set -euo pipefail
            python -m venv /tmp/venv
            /tmp/venv/bin/pip install --quiet build
            /tmp/venv/bin/pip freeze --all | sed "s/^/build tool: /"
            # sdist first, then the wheel built from that sdist.
            /tmp/venv/bin/python -m build --outdir /dist /src > /tmp/build.log 2>&1 \
                || { cat /tmp/build.log; exit 1; }
            ls -l /dist
        ' 2>&1 | tee "${RESULTS_DIR}/dist.log"
    [ "${PIPESTATUS[0]}" -eq 0 ] || status=1
    rm -rf "${source_dir}"
    [ "${status}" -eq 0 ] || return "${status}"

    for kind in wheel sdist; do
        if [ "${kind}" = wheel ]; then
            artifact="$(cd "${REPO_DIR}/dist" && ls -- *.whl)"
        else
            artifact="$(cd "${REPO_DIR}/dist" && ls -- *.tar.gz)"
        fi
        echo "== stage: fresh install of ${artifact}" | tee -a "${RESULTS_DIR}/dist.log"
        docker run --rm \
            --user "$(id -u):$(id -g)" \
            --env HOME=/tmp \
            --env PIP_CACHE_DIR=/pip-cache \
            --env PIP_DISABLE_PIP_VERSION_CHECK=1 \
            --env PYTHONDONTWRITEBYTECODE=1 \
            --env ASSISTANT_DIST_ARTIFACT="/dist/${artifact}" \
            --volume "${REPO_DIR}/dist:/dist:ro" \
            --volume "${REPO_DIR}/tests/install:/install:ro" \
            --volume "${REPO_DIR}/tests/test_configuration.py:/install-config/test_configuration.py:ro" \
            --volume "${REPO_DIR}/.cache/pip:/pip-cache" \
            --volume "${RESULTS_DIR}:/results" \
            --workdir /tmp \
            "${PYTHON_IMAGE}" \
            bash -c '
                set -euo pipefail
                python -m venv /tmp/venv
                /tmp/venv/bin/pip install --quiet "${ASSISTANT_DIST_ARTIFACT}" pytest
                /tmp/venv/bin/python -m pytest -p no:cacheprovider -ra \
                    --rootdir=/install --junitxml="/results/dist-$1-junit.xml" \
                    /install /install-config
            ' bash "${kind}" 2>&1 | tee -a "${RESULTS_DIR}/dist.log"
        [ "${PIPESTATUS[0]}" -eq 0 ] || status=1
    done
    return "${status}"
}

# The image ships Chromium for playwright 1.58.0 (PLAYWRIGHT_BROWSERS_PATH) but
# no ensurepip, so the venv borrows the system pip.
run_dom_suite() {
    echo "== stage: DOM suite (${PLAYWRIGHT_IMAGE})"
    docker run --rm \
        --user "$(id -u):$(id -g)" \
        --ipc=host \
        --env HOME=/tmp \
        --env PIP_CACHE_DIR=/workspace/.cache/pip \
        --env PIP_DISABLE_PIP_VERSION_CHECK=1 \
        --env PYTHONDONTWRITEBYTECODE=1 \
        --env EDX_PLATFORM_BASELINE=/baseline \
        --volume "${REPO_DIR}:/workspace" \
        --volume "${BASELINE_DIR}:/baseline:ro" \
        --workdir /workspace \
        "${PLAYWRIGHT_IMAGE}" \
        bash -c '
            set -euo pipefail
            python3 -m venv --system-site-packages --without-pip /tmp/venv
            /tmp/venv/bin/python -m pip install --quiet --editable "/workspace[test,dom]"
            /tmp/venv/bin/python -m pytest -p no:cacheprovider tests/dom --browser chromium \
                --output=/tmp/playwright-results \
                --junitxml=artifacts/test/dom-junit.xml "$@"
        ' bash "$@" 2>&1 | tee "${RESULTS_DIR}/dom.log"
    return "${PIPESTATUS[0]}"
}

export_baseline
status=0
run_python_suite "$@" || status=$?
run_dist_suite || status=$?
run_dom_suite "$@" || status=$?
exit "${status}"

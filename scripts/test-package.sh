#!/usr/bin/env bash
# Packaging build/install stage (SPEC section 8 seam 5 / plan section 7.1):
#
#   1. Build a wheel and an sdist inside public ``python:3.11-slim``.
#   2. Assert both artifacts carry the migrations, templates, and static
#      JS/CSS/vendor package data.
#   3. Install each artifact into a FRESH ``python:3.11-slim`` container that
#      has never seen ``chatgpt-xblock``, and run
#      ``scripts/package_checks.py`` there (import chatgptxblock fails, plugin
#      imports + configuration checks + entry-point registration resolve).
#
# No ``docker build``, no private images, and ``~/src/chatgpt-xblock`` is never
# mounted.
set -euo pipefail

cd "$(dirname "$0")/.."

IMAGE="python:3.11-slim"
DIST_DIR="dist"

rm -rf "${DIST_DIR}" build
mkdir -p "${DIST_DIR}"

echo "==> Build wheel + sdist (${IMAGE})"
docker run --rm \
  -v "$(pwd)":/workspace \
  -w /workspace \
  "${IMAGE}" \
  bash -c 'python -m pip install --no-cache-dir build && python -m build --outdir /workspace/dist'

WHEEL=$(find "${DIST_DIR}" -maxdepth 1 -name '*.whl' | sort | head -n 1)
SDIST=$(find "${DIST_DIR}" -maxdepth 1 -name '*.tar.gz' | sort | head -n 1)

if [[ -z "${WHEEL}" || -z "${SDIST}" ]]; then
  echo "ERROR: build did not produce both a wheel and an sdist" >&2
  exit 1
fi

echo "==> Assert package data in wheel + sdist"
docker run --rm -i \
  -e WHEEL="${WHEEL}" \
  -e SDIST="${SDIST}" \
  -v "$(pwd)":/workspace \
  -w /workspace \
  "${IMAGE}" \
  python - <<'PY'
import os
import tarfile
import zipfile

required = [
    "openedx_ai_assistant/migrations/0001_initial.py",
    "openedx_ai_assistant/migrations/__init__.py",
    "openedx_ai_assistant/templates/openedx_ai_assistant/fragment.html",
    "openedx_ai_assistant/static/openedx_ai_assistant/css/ai-assistant.css",
    "openedx_ai_assistant/static/openedx_ai_assistant/js/ai-assistant.js",
    "openedx_ai_assistant/static/openedx_ai_assistant/vendor/marked.umd.js",
    "openedx_ai_assistant/static/openedx_ai_assistant/vendor/purify.min.js",
]

wheel = os.environ["WHEEL"]
sdist = os.environ["SDIST"]

with zipfile.ZipFile(wheel) as zf:
    wheel_names = set(zf.namelist())
missing = [rel for rel in required if rel not in wheel_names]
assert not missing, f"wheel is missing package data: {missing}"

with tarfile.open(sdist, "r:gz") as tf:
    sdist_names = set(tf.getnames())
missing = [
    rel for rel in required if not any(name.endswith(rel) for name in sdist_names)
]
assert not missing, f"sdist is missing package data: {missing}"

print(f"artifact package data OK ({len(required)} required files in each)")
PY

for artifact in "${WHEEL}" "${SDIST}"; do
  echo "==> Fresh install + installed-distribution checks for ${artifact}"
  docker run --rm \
    -v "$(pwd)":/workspace \
    -w /workspace \
    "${IMAGE}" \
    bash -c "python -m pip install --no-cache-dir '/workspace/${artifact}' && cd /tmp && python /workspace/scripts/package_checks.py"
done

echo "==> Packaging build/install checks passed"

# Test results — fresh full verification

## Overall outcome

**PASS — review-fix round 2/3 fresh verification.** On 2026-11-30, after the native dynamic-tab finding was fixed and all round-2 reports were dispositioned, the complete required matrix ran once from final implementation/disposition HEAD `df4c16b98a07a31ba7cfe982c19aaa4ed082839a` (production implementation `1c037135574f80048b489b31f78e35fd1b2af17f` plus documentation-only `df4c16b`) through the single canonical command:

```sh
make test
```

The command exited **0**. There were **165 passed, 0 failed, 0 skipped pytest tests** (**160 non-browser = 156 application/security/tab/signature/migration + 4 distribution/full-baseline**, plus **5 Chromium**) and **2 additional successful fresh-container artifact-install smoke checks**. No test was skipped or used as a substitute for the full matrix, and no implementation or test file was changed. All Standards/Spec round-2 findings are dispositioned and now covered by this green full matrix; no finding was waived. The new native dynamic collection/menu regression is included in the 156-test suite.

- Complete exact stdout/stderr: [`artifacts/verification/review-round-2-matrix.log`](artifacts/verification/review-round-2-matrix.log) (SHA-256 `da7c7f1073dfb6c635dbbc654b27917dd8ab4f92316485b8025919b0c3922a37`).
- Machine-readable suite names, commands, counts, environment and outputs: [`artifacts/verification/review-round-2-matrix.json`](artifacts/verification/review-round-2-matrix.json).
- Final Chromium screenshot: [`artifacts/assistant.png`](artifacts/assistant.png) (SHA-256 `ae31a1ffc2648c97aca760ca2e22fe4bd692783453862fa8653263b9c07c43d1`).
- Round-2 reviews: [`artifacts/review/standards-round-2.md`](artifacts/review/standards-round-2.md) and [`artifacts/review/spec-round-2.md`](artifacts/review/spec-round-2.md); RED/GREEN fix evidence: [`artifacts/tdd/review-round-2.log`](artifacts/tdd/review-round-2.log).

## Environment and fixed references

| Item | Exact value |
| --- | --- |
| Target | `/home/bench/src/openedx-ai-assistant`, branch `glm/init-implementation` |
| `BASE_SHA` | `347587b0439c2102dda21ad1444bd49e8e1e2a81` |
| Tested final review-fix/disposition HEAD | `df4c16b98a07a31ba7cfe982c19aaa4ed082839a` (implementation `1c037135574f80048b489b31f78e35fd1b2af17f`) |
| Docker server | `29.10.0` |
| Python image | `python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34` (`python@sha256:703284...8a34`), Python 3.11 |
| Browser image | `mcr.microsoft.com/playwright/python:v1.51.0-noble@sha256:885e4d785085ec83d4dbfcd36c0870e076d926fc76bd52c7e424545782e98e73` (`mcr.microsoft.com/playwright/python@sha256:885e4d...8e73`) |
| Browser runner | Playwright `1.51.0`, Chromium; image Python 3.12, with `--ignore-requires-python` only for this DOM runner |
| Versions in Python distribution run | Django `5.2.11`, OpenAI `2.54.0`, pytest `9.2.0` |
| `/home/bench/src/edx-platform` | `83d5f8ad8406100c592860326a9b41d0d1ab5933`, branch `open-release/ulmo-sms.master`, clean; read-only mount for source signatures/requirements only |
| `/home/bench/src/chatgpt-xblock` | `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82`, clean; never mounted into a test container |
| Baseline requirement proof | `django==5.2.11`; `openai==0.28.1` is rejected by `openai>=1,<3`; replacing only that argument resolves with Django `5.2.11` and bounded OpenAI |

Only public, digest-pinned images ran; there was no custom image build, full LMS installation, host-language test execution, database service, provider credential, or live network provider call.

## Full canonical command stages and results

`make test` invokes `./scripts/test.sh`; that script first invokes `./scripts/test-distribution.sh`, then the non-browser and browser stages below. These are the exact internal commands executed by the canonical command (with `$ROOT`, `$EDX_PLATFORM_SOURCE`, and `$ARTIFACTS` as defined by the scripts).

### Distribution, static independence, dependency resolution, wheel and sdist

```sh
docker run --rm \
  -v "$ROOT:/workspace" \
  -v "$EDX_PLATFORM_SOURCE:/edx-platform:ro" \
  -v "$ARTIFACTS:/dist" \
  -w /workspace \
  -e EDX_PLATFORM_SHA=83d5f8ad8406100c592860326a9b41d0d1ab5933 \
  python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34 \
  sh -ec 'apt-get update && apt-get install -y --no-install-recommends git pkg-config libmariadb-dev && git config --global --add safe.directory /edx-platform && python -m pip install -e ".[test]" build && python -m pytest -q tests/test_distribution.py && python -m build --outdir /dist && python -c "from importlib.metadata import version; print(\"Verified Django \" + version(\"Django\") + \", openai \" + version(\"openai\"))"'
```

Result: **4 passed, 0 failed, 0 skipped** (`4 passed in 153.69s (0:02:33)`). This covers wheel/sdist asset and metadata checks, independent virtual-environment installs, forbidden-import/source scans, absence of copied `ai_endpoint.py`, operations-document checks, and the full pinned-SHA `requirements/edx/base.txt` resolver proof: the original baseline fails on exactly `openai==0.28.1` versus `openai>=1,<3`, while replacing only that one baseline argument resolves successfully with every other baseline requirement retained.

The build completed and printed `Verified Django 5.2.11, openai 2.54.0`. Two additional fresh public Python containers, with only the selected artifact and the read-only verifier script mounted, then ran:

```sh
python -m pip install /dist/*.whl && python /scripts/verify_installed.py
python -m pip install /dist/*.tar.gz && python /scripts/verify_installed.py
```

Wheel result: **1/1 container smoke check passed**. sdist result: **1/1 container smoke check passed**. Each printed that Django `5.2.11`/OpenAI `2.54.0` were installed, `chatgptxblock` import failed as required, and package imports, entry points, placeholder configuration, migration, template, static and vendor assets were present. These two container checks are additional to, not included in, the 165 pytest total. Each container was newly created and had never seen `chatgpt-xblock`.

### Python application, adapter, security and migration suites

```sh
docker run --rm \
  -v "$ROOT:/workspace" \
  -v "$EDX_PLATFORM_SOURCE:/edx-platform:ro" \
  -w /workspace \
  -e EDX_PLATFORM_SHA=83d5f8ad8406100c592860326a9b41d0d1ab5933 \
  python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34 \
  sh -ec 'apt-get update && apt-get install -y --no-install-recommends git && git config --global --add safe.directory /edx-platform && python -m pip install -e ".[test]" && python -m pytest -q tests --ignore=tests/browser --ignore=tests/test_distribution.py'
```

Result: **156 passed, 0 failed, 0 skipped** (`156 passed in 2.96s`). Together with the 4 distribution tests, this is **160 passing non-browser tests**. This includes the round-2 installed-entry-point regression that executes the pinned LMS plugin manager, dynamic collector and full menu assembly, plus the round-1 route-capture, real access-denial translation, staff-only public-context exclusion, production LMS-dispatch, configuration-boundary, license/ignore and pinned-source signature regressions.

These tests cover packaging/LMS registration; the configuration matrix; enabled/disabled tab and safe fragment behavior; source-signature verification of all LMS adapter seams at `EDX_PLATFORM_SHA`; persistence, per-user/per-course isolation, bounds, concurrency and migration apply/reverse; moderation/provider ordering, failure mapping and secret containment; authorized course-scoped HTTP, CSRF, JSON validation and provider-error responses. SQLite and source-verified fakes are used; no real LMS symbols are discovered or imported from the read-only source mount.

### Browser/Chromium DOM and legacy smoke

```sh
docker run --rm \
  -v "$ROOT:/workspace" \
  -w /workspace \
  mcr.microsoft.com/playwright/python:v1.51.0-noble@sha256:885e4d785085ec83d4dbfcd36c0870e076d926fc76bd52c7e424545782e98e73 \
  sh -ec 'python -m pip install --ignore-requires-python -e ".[test]" playwright==1.51.0 && python -m pytest -q tests/browser'
```

Result: **5 passed, 0 failed, 0 skipped** (`5 passed in 3.50s`). Real shipped HTML/JS/CSS ran against mocked HTTP. Coverage includes history/empty states, success/failure/reload, reset confirm/cancel, loading and one-flight controls, keyboard behavior, accessible status, user escaping and assistant HTML/URL sanitization, responsive layout, RequireJS-before-assets legacy smoke and duplicate initialization. The final screenshot was saved and committed.

## Counts summary

| Suite/check | Passed | Failed | Skipped | Evidence |
| --- | ---: | ---: | ---: | --- |
| Distribution/static independence/full-baseline dependency resolution | 4 | 0 | 0 | full log line 405; JSON suite record |
| Python application/security/tab/LMS-adapter/migration/signature tests | 156 | 0 | 0 | full log line 1085; JSON suite record |
| Chromium DOM/legacy tests | 5 | 0 | 0 | full log line 1195; JSON suite record |
| **All pytest tests** | **165** | **0** | **0** | canonical command exit 0 |
| Fresh wheel container smoke | 1 | 0 | 0 | full log line 674; JSON suite record |
| Fresh sdist container smoke | 1 | 0 | 0 | full log line 767; JSON suite record |

## TDD evidence and implementation commits

The actual red→green output for vertical slices is retained under `artifacts/tdd/`:

1. `packaging-and-plugin-discovery.log` — packaging registration: initial failure, then green.
2. `advanced-settings-validation.log` — schema validation: initial and matrix failures, then green.
3. `enabled-native-tab-and-safe-fragment.log` — missing fragment and canonical-key regression, then green.
4. `isolated-persistent-history-and-reset.log` — missing application interface, SQLite concurrency/migration corrections, then green.
5. `moderated-successful-multi-turn-ask.log` — missing ask orchestration, then bounded conversation green.
6. `real-openai-sdk-guardrails-and-safe-failures.log` — missing provider and error-matrix failures, then green.
7. `authorized-course-scoped-http-api.log` — route 404 and implementation-test mapping failures, then green.
8. `legacy-accessible-browser-conversation.log` — missing shipped assets and accessibility regression, then Chromium green.
9. `installation-dependency-resolution-and-operations.log` — absent installed-artifact verifier, then distribution/install green.

Implementation, verification and review-fix commits from `BASE_SHA` through the tested disposition HEAD, oldest first:

```text
67bd7b6 docs: record pinned integration reconnaissance
a3f0537 docs: define implementation architecture and TDD slices
5abaaf0 feat: register AI Assistant plugin
65d78e3 feat: validate course assistant settings
19bd561 feat: enable native assistant course tab
b10580c feat: isolate persistent assistant history
e670b15 feat: orchestrate moderated multi-turn asks
f367b6b feat: harden OpenAI provider failures
924ca77 feat: secure course-scoped assistant HTTP API
077efa3 feat: add accessible legacy assistant conversation
2718edf test: verify independent distribution installation
0c1ef1e test: record fresh full verification evidence
256bc4b fix: close review-round-1 LMS and verification gaps
ae175a7 docs: disposition review-round-1 findings
595c16f test: verify review-round-1 full matrix
1c03713 fix: register assistant through native dynamic tabs
df4c16b docs: disposition review-round-2 native tab findings
306e63c test: verify review-round-2 full matrix
<this commit> docs: finalize delivery artifacts
```

The `306e63c` evidence commit contains only this report, the handoff update, `artifacts/verification/review-round-2-*`, and the regenerated required screenshot. The fresh final Spec re-review is now **PASS**, preserved verbatim in `artifacts/review/spec-round-2.md`. The final `<this commit>` inventory entry is the metadata-only delivery commit; its actual SHA is reported by Git because a committed file cannot contain its own commit hash.

## Limitations and checkout boundaries

- **Not run:** real-LMS integration/manual post-deploy checks. Plugin discovery, Studio Advanced Settings rendering, native inherited roles/enrollment and menu assembly, generic course-tab shell rendering/styling, live migration/restart/static behavior, and real browser operation on an Ulmo LMS still require the README manual checklist.
- **Not run:** manual real-provider authentication, moderation and completion calls. Automated provider tests use mocked SDK/network boundaries; browser HTTP is mocked.
- Playwright's public noble image supplies Python 3.12; its DOM result is not Python 3.11 product compatibility evidence. All product, build, resolver and fresh-install checks used Python 3.11.
- At verification, the target had only evidence/generated-test output changes; both read-only reference checkouts remained at the pinned SHAs above with empty `git status --short`. No reference file was changed.

## Final delivery status

- **PASS:** fresh final Spec re-review at `306e63cefb2c94d22648c24b3fdc4c486f976e14` found no issues. Both Standards and Spec axes, all rounds and all dispositions, are aggregated in `REVIEW.md`; **2 fix rounds** were used and no finding remains unresolved.
- Final verified implementation HEAD is `306e63cefb2c94d22648c24b3fdc4c486f976e14`; delivery documentation is a metadata-only descendant. No product or test code changed after the green matrix above.
- Final delivery inspection rechecked the target on `glm/init-implementation`, the origin URL and branch push, the non-empty fixed-BASE diff and full log, the sole target worktree and expected local/remote refs, committed package/evidence presence, and both reference checkouts at their pinned SHAs with empty status/diff.
- `RESULT.json` records `status: complete`, exact suites/commands/counts, fixed reference pins, zero push failures, empty unresolved findings, and the manual not-run checks. The `pr` skill was unavailable in the accessible configured paths, so `PR_BODY.md` follows SPEC section 11 directly.
- Final `git status --short`: target clean after the delivery commit; edx-platform clean at `83d5f8ad8406100c592860326a9b41d0d1ab5933`; chatgpt-xblock clean at `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82`.

# TEST_RESULTS

Verification of `deepseek/init-implementation` (PROMPT.md step 4). Run from a
clean checkout by a fresh verification subagent. The whole matrix was reproduced
through the single documented command `scripts/test.sh` (`make test` delegates
to it). Exit code: **0**.

## 1. Checkout state

Final implementation/verification HEAD: `c46db872c804db025f7df7ab113d23af0a7af306`
(67 commits after `BASE_SHA`). Delivery artifacts (this finalized report,
`REVIEW.md` round 2, `artifacts/review/spec-round-2.md`, `PR_BODY.md`,
`RESULT.json`) are committed on top; the delivery commit SHA is recorded as
`final_sha` in `RESULT.json`.

| checkout | path | branch | HEAD | status |
|---|---|---|---|---|
| target | `/home/bench/src/openedx-ai-assistant` | `deepseek/init-implementation` | `c46db872c804db025f7df7ab113d23af0a7af306` | clean after commit |
| edx-platform (read-only) | `~/src/edx-platform` | `open-release/ulmo-sms.master` | `83d5f8ad8406100c592860326a9b41d0d1ab5933` | clean (unchanged) |
| chatgpt-xblock (read-only) | `~/src/chatgpt-xblock` | `main` | `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82` | clean (unchanged) |

- `BASE_SHA` = `347587b0439c2102dda21ad1444bd49e8e1e2a81`
- `EDX_PLATFORM_SHA` = `83d5f8ad8406100c592860326a9b41d0d1ab5933`
- `git diff BASE_SHA..HEAD` is non-empty (131 files, +25218/-5, 67 commits).
- Hostname `staging-bench-deepseek` maps to branch `deepseek/init-implementation`.

Both reference checkouts were verified byte-for-byte unchanged: `git status
--short` empty and HEAD unchanged before and after the run.

## 2. Final commit list

```
c46db87 Update handoff after verification rerun
5a17c42 Verify full test matrix rerun after review-fix round 1
3c26d3c Review round 1: finalize dispositions + handoff
dd84df2 Review fix round 1: safe empty/unknown provider responses + config guard parity + moderation tests
f19991a Review round 1: standards + spec reports and triage
a93a168 Verify full test matrix green (step 4)
fd77dd6 Mark slice 28 done in handoff
4098afd Slice 28: README docs checklist (red -> green)
82e9bec Mark slice 27 done in handoff
f8dccf3 Slice 27: security scan + learner-safe error tests (red -> green)
64a6152 Mark slice 26 done in handoff
98995c9 Slice 26: dependency resolution vs base.txt (red -> green)
daf9b9a Mark slice 25 done in handoff
09a350e Slice 25: independence scan (red -> green)
9e9a488 Mark slice 24 done in handoff
53c31d8 Slice 24: packaging build/install (red -> green)
a916d3f Mark slice 23 done in handoff
b144dd4 Slice 23: legacy smoke — RequireJS before plugin assets (red -> green)
fd9f290 Mark slice 22 done in handoff
89758df Slice 22: DOM reset interaction (red -> green)
a16aa77 Mark slice 21 done in handoff
a8a2230 Slice 21: DOM ask interaction (red -> green)
8c2e763 Mark slice 20 done in handoff
e526405 Slice 20: DOM render of real page against mocked HTTP (red -> green)
f36e59f Mark slice 19 done in handoff
ac9f1d9 Slice 19: generic course-tab page fragment (red -> green)
5a87e0d Mark slice 18 done in handoff
21036cd Slice 18: cross-course/cross-user isolation tests (red -> green)
9b7b0a4 Mark slice 17 done in handoff
67ecb5e Slice 17: reset HTTP endpoint (red -> green)
771ed24 Mark slice 16 done in handoff
b608ece Slice 16: history HTTP endpoint (red -> green)
f861835 Mark slice 15 done in handoff
ef5878f Slice 15: ask HTTP endpoint (red -> green)
a59231e Mark slice 14 done in handoff
33556fa Slice 14: concurrency (red -> green)
b1d48ea Mark slice 13 done in handoff
848c274 Slice 13: SPEC section 4 limits (red -> green)
fbed963 Mark slice 12 done in handoff
72932e0 Slice 12: system prompt + public course overview (red -> green)
f1ec5be Mark slice 11 done in handoff
06bd71b Slice 11: moderation guardrails (red -> green)
c4308f0 Update handoff HEAD after tidy commit
d83cc36 Tidy blank line in providers
c0895e9 Mark slice 10 done in handoff
f6f33af Slice 10: chat provider-failure path (red -> green)
3b7c68a Mark slice 9 done in handoff
075aa10 Slice 9: conversations.chat happy path (red -> green)
4680eaa Mark slice 8 done in handoff
8405c8c Slice 8: OpenAI adapter client construction (red -> green)
19ba53f Mark slice 7 done in handoff
407c63f Slice 7: conversations.history returns server-truth messages (red -> green)
aa1ce66 Mark slice 6 done in handoff
d9c7837 Slice 6: Conversation/ConversationMessage persistence models (red -> green)
e19d119 Mark slice 5 done in handoff
afb510b Slice 5: tab enablement matrix (red -> green)
90fbe84 Mark slice 4 done in handoff
1b3321f Slice 4: tab attributes + course-tab entry-point discovery (red -> green)
c323e2d Mark slice 3 done in handoff
052e0e9 Slice 3: pure course-configuration validator (red -> green)
f83f627 Mark slice 2 done in handoff
4e4f49b Add lms.py seam + source-verified signature test (slice 2)
401ef48 Mark slice 1 done in handoff
9d42a42 Add packaging metadata and package skeleton (slice 1 green)
1e4e1a9 Add slice 1 packaging test (red) and test runner
c053286 Add implementation plan and handoff update
21a2cd6 Add reconnaissance handoff with pins and integration pointers
```

## 3. Exact Docker commands, images, and outcomes

Images were public only; no `docker build`, no private/`epflcede/*` images.
`~/src/chatgpt-xblock` was never mounted. `~/src/edx-platform` is used only to
read `requirements/edx/base.txt` at `EDX_PLATFORM_SHA` (via `git show`); it is
never mounted into project import/test paths.

Image digests captured at run time:

- `python:3.11-slim` → `sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34`
- `mcr.microsoft.com/playwright/python:v1.49.1-noble` → `sha256:42e251ec3238672c931be6c3565ff279690ae072c3e22058128d0412494f6866`

### Python suite (`python:3.11-slim`)

```bash
docker run --rm \
  -e EDX_PLATFORM_SHA=83d5f8ad8406100c592860326a9b41d0d1ab5933 \
  -v "$(pwd)":/workspace -w /workspace \
  python:3.11-slim \
  bash -c 'python -m pip install --no-cache-dir -e ".[test]" && python scripts/independence_scan.py && python scripts/security_scan.py && python -m pytest'
```

Outcome: **202 passed, 0 failed, 0 skipped** (independence scan + security scan
run before pytest; both passed or the `set -euo pipefail` wrapper would have
exited non-zero).

### Dependency resolution vs `requirements/edx/base.txt` (`python:3.11-slim`)

```bash
git -C ~/src/edx-platform show 83d5f8ad8406100c592860326a9b41d0d1ab5933:requirements/edx/base.txt > /tmp/base.txt
docker run --rm \
  -e EDX_PLATFORM_SHA=83d5f8ad8406100c592860326a9b41d0d1ab5933 \
  -v "$(pwd)":/workspace -v /tmp/base.txt:/base.txt:ro -w /workspace \
  python:3.11-slim \
  bash -c 'python scripts/dependency_resolver.py --base-txt /base.txt --report /workspace/artifacts/dependency-resolution.json'
```

Outcome: **passed**. Machine-readable proof at `artifacts/verification/deps.json`
(copied from `artifacts/dependency-resolution.json`): the only conflict against
`base.txt` is the documented `openai` pin mismatch (`openai>=1,<3` vs
`openai==0.28.1`); every other declared dependency resolves with the base pins.

### Packaging build + fresh install (`python:3.11-slim`)

```bash
docker run --rm -v "$(pwd)":/workspace -w /workspace python:3.11-slim \
  bash -c 'python -m pip install --no-cache-dir build && python -m build --outdir /workspace/dist'
# package-data assertion, then for each of wheel and sdist:
docker run --rm -v "$(pwd)":/workspace -w /workspace python:3.11-slim \
  bash -c "python -m pip install --no-cache-dir '/workspace/<artifact>' && cd /tmp && python /workspace/scripts/package_checks.py"
```

Outcome: **passed** for both artifacts
`dist/openedx_ai_assistant-0.1.0-py3-none-any.whl` and
`dist/openedx_ai_assistant-0.1.0.tar.gz`. Each fresh container (never saw
`chatgpt-xblock`) proved: `import chatgptxblock` fails, plugin imports +
configuration validation pass, entry points resolve, and the 7 required
non-Python/migration assets are present.

### DOM suite (`mcr.microsoft.com/playwright/python:v1.49.1-noble`)

```bash
docker run --rm -v "$(pwd)":/workspace -w /workspace \
  mcr.microsoft.com/playwright/python:v1.49.1-noble \
  bash -c 'python -m pip install --no-cache-dir -e ".[dom]" && python -m pytest -W ignore::pytest.PytestConfigWarning tests_dom'
```

Outcome: **12 passed, 0 failed, 0 skipped** (Chromium).

## 4. Per-suite counts

| suite | passed | failed | skipped | command |
|---|---|---|---|---|
| Python (pytest, incl. independence + security scans) | 202 | 0 | 0 | `scripts/test.sh` → python:3.11-slim |
| DOM (Playwright/Chromium) | 12 | 0 | 0 | `scripts/test.sh` → playwright/python:v1.49.1-noble |
| Dependency resolution | passed (boolean) | — | — | `scripts/test.sh` → `scripts/test-deps.sh` |
| Packaging build + fresh install | passed (wheel + sdist) | — | — | `scripts/test.sh` → `scripts/test-package.sh` |

No test was skipped. Machine-readable per-suite logs:

- `artifacts/verification/run.log` — full `scripts/test.sh` output (exit 0)
- `artifacts/verification/pytest.json` — pytest JSON report (202 passed / 202 collected)
- `artifacts/verification/dom.json` — DOM JSON report (12 passed / 12 collected)
- `artifacts/verification/deps.json` — dependency-resolution JSON proof
- `artifacts/verification/package.json` — packaging stage summary

Dependency pins verified at `EDX_PLATFORM_SHA` (`requirements/edx/base.txt`):
`django==5.2.11`, `openai==0.28.1`, `edx-django-utils==8.0.1`,
`edx-opaque-keys[django]==3.0.0`, `web-fragments==3.1.0`. The plugin declares
`Django>=5.2,<5.3`, `openai>=1,<3`, `edx-django-utils>=8.0,<9`,
`edx-opaque-keys[django]>=3.0,<4`, `web-fragments>=3.1,<4`; the only declared
conflict with `base.txt` is `openai` (documented).

## 5. Representative red → green evidence

- **Before (red):** `artifacts/tdd/slice-01.log` — `tests/test_packaging.py`
  collected 10 tests and reported `10 failed` (missing metadata/entry points/
  package skeleton). This is the persisted failing output for slice 1.
- **After (green):** `artifacts/verification/run.log` — the whole matrix now
  passes: 202 Python + 12 DOM, plus dependency-resolution and packaging stages.
- Per-slice red evidence for all 28 slices is committed under `artifacts/tdd/`
  (`slice-01.log` … `slice-28.log`), each capturing the specific failing test
  output before the corresponding minimal implementation landed.

## 6. Source-verified fakes vs real-LMS checks

### Ran against source-verified fakes

- `lms.py` is the only module importing edx-platform. `tests/fake_lms.py`
  injects fake edx modules before import; `tests/test_lms_signatures.py`
  (a) pins `EDX_PLATFORM_SHA` to `83d5f8ad8406100c592860326a9b41d0d1ab5933`,
  (b) parses the committed baseline source fixtures under
  `tests/fixtures/edx_platform/` (SHA file matches the pin), and (c) asserts
  each wrapped symbol's parameters match the baseline and the fake.
- All authorization/enrollment/staff checks, modulestore `get_course`,
  `CourseOverview`, and course-key fields are exercised through these fakes.
- Tab enablement, HTTP ask/history/reset, persistence/isolation, provider/
  moderation, limits, prompt, and DOM behavior all run against the fakes and a
  mocked provider/HTTP layer — no real LMS and no real network.

### NOT run (real LMS only; manual post-deploy check)

- Real LMS integration and rendering through `course_tab_view`/LMS shell.
- Real modulestore `get_course`, `CourseOverview`, enrollment, and staff
  authorization against a running Open edX instance.
- Real provider/gateway network calls and real gateway moderation.
- Real MySQL/MongoDB persistence and real migration apply/rollback on an LMS.

These are explicitly out of scope per SPEC section 8/9 and are documented in the
README as a manual post-deploy check. They were never claimed as run.

## 7. Final `git status --short`

```
# /home/bench/src/openedx-ai-assistant  (target)
(clean after committing delivery artifacts: TEST_RESULTS.md, REVIEW.md round 2,
 artifacts/review/spec-round-2.md, PR_BODY.md, RESULT.json, AGENT_HANDOFF.md)

# ~/src/edx-platform  (read-only)
(empty — unchanged)

# ~/src/chatgpt-xblock  (read-only)
(empty — unchanged)
```

Note: `scripts/test.sh`'s DOM stage rewrites the committed screenshot
`artifacts/dom-slice-20.png` on every run (the test saves a fresh screenshot to
that path). The verification run restored it to the committed byte state before
commit so the tree stays clean; this is a pre-existing test-side behavior, not a
correctness failure.

---

# Post-review-fix rerun (PROMPT.md step 4, after fix round 1)

Verification rerun after review-fix round 1 (`dd84df2` + `3c26d3c`). Fresh
subagent; prior counts were not trusted. Whole matrix reproduced through the
single documented command `scripts/test.sh`. Exit code: **0**.

## Rerun checkout state

| checkout | path | branch | HEAD | status |
|---|---|---|---|---|
| target | `/home/bench/src/openedx-ai-assistant` | `deepseek/init-implementation` | `3c26d3c3194f989aa50fa5baf3cbd2c4a3df097f` | clean before run |
| edx-platform (read-only) | `~/src/edx-platform` | `open-release/ulmo-sms.master` | `83d5f8ad8406100c592860326a9b41d0d1ab5933` | clean (unchanged) |
| chatgpt-xblock (read-only) | `~/src/chatgpt-xblock` | `main` | `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82` | clean (unchanged) |

- `BASE_SHA` = `347587b0439c2102dda21ad1444bd49e8e1e2a81`
- `EDX_PLATFORM_SHA` = `83d5f8ad8406100c592860326a9b41d0d1ab5933`
- `git diff BASE_SHA..HEAD` non-empty: 124 files, +24138/-5 (65 commits).
- Both reference checkouts verified unchanged before and after the rerun.

## Rerun per-suite counts (fresh, machine-readable)

| suite | passed | failed | skipped | command |
|---|---|---|---|---|
| Python (pytest, incl. independence + security scans) | 222 | 0 | 0 | `scripts/test.sh` → `python:3.11-slim` |
| DOM (Playwright/Chromium) | 12 | 0 | 0 | `scripts/test.sh` → `mcr.microsoft.com/playwright/python:v1.49.1-noble` |
| Dependency resolution | passed (boolean) | — | — | `scripts/test.sh` → `scripts/test-deps.sh` |
| Packaging build + fresh install | passed (wheel + sdist) | — | — | `scripts/test.sh` → `scripts/test-package.sh` |

No test failed or was skipped.

Docker image tags + digests (identical to the original run; public images only):

- `python:3.11-slim` → `sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34`
- `mcr.microsoft.com/playwright/python:v1.49.1-noble` → `sha256:42e251ec3238672c931be6c3565ff279690ae072c3e22058128d0412494f6866`

Fresh machine-readable evidence (rerun- prefix):

- `artifacts/verification/rerun-run.log` — full `scripts/test.sh` output (exit 0)
- `artifacts/verification/rerun-pytest.json` — pytest JSON report (222 passed / 222 collected)
- `artifacts/verification/rerun-dom.json` — DOM JSON report (12 passed / 12 collected)
- `artifacts/verification/rerun-deps.json` — dependency-resolution proof (only `openai` conflicts with `base.txt`)
- `artifacts/verification/rerun-package.json` — packaging stage summary
- `artifacts/verification/rerun-pytest-json.log`, `rerun-dom-json.log` — JSON-report console captures

Dependency resolution re-proved: only the documented `openai>=1,<3` vs
`openai==0.28.1` conflict; every other declared dependency resolves with the
`base.txt` pins at `EDX_PLATFORM_SHA`. Packaging re-proved for both wheel and
sdist: fresh install, `import chatgptxblock` fails, plugin imports +
configuration validation pass, entry points resolve, and the 7 required
non-Python/migration assets are present.

The rerun's DOM stage rewrote `artifacts/dom-slice-20.png`; it was restored to
the committed byte state before commit (pre-existing test-side behavior, not a
correctness failure).

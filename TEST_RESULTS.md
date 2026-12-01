# TEST_RESULTS

Final result: **GREEN** on the final code (`67bef51`, last code change; fix round 1 of 3). The numbers below come from the last step-4 verification run (fresh subagent, commit `1e99f1f`, tested tree `c355be0`). The step-8 delivery commits after it change only reports (`REVIEW.md`, `TEST_RESULTS.md`, `PR_BODY.md`, `RESULT.json`, `AGENT_HANDOFF.md`, `artifacts/review/*round-2.md`), so the suite was not rerun for them.

Previous run: initial step-4 verification on `99bb48e` (fix round 0), GREEN with python 361, wheel 100, sdist 100, DOM 44 passed, 0 failed, 0 skipped.

## Checkouts

| Checkout | Branch | HEAD | `git status --short` |
|---|---|---|---|
| `/home/bench/src/openedx-ai-assistant` (target) | `claude/init-implementation` | tested `c355be0520e93b77ae5802de8db22725d6bf2ca7` (round-1 fixes `67bef51` + handoff commit) | clean before the run; after it only the regenerated `artifacts/test/*` |
| `/home/bench/src/edx-platform` (read-only reference) | `open-release/ulmo-sms.master` | `83d5f8ad8406100c592860326a9b41d0d1ab5933` (= EDX_PLATFORM_SHA, unchanged) | empty |
| `/home/bench/src/chatgpt-xblock` (read-only reference) | `main` | `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82` (unchanged) | empty |

- BASE_SHA: `347587b0439c2102dda21ad1444bd49e8e1e2a81`
- Commits BASE_SHA..tested HEAD: 30 (`git log --oneline 347587b..c355be0`); the tested HEAD was already on `origin/claude/init-implementation`.
- Final commit list: `git log --oneline 347587b..1e99f1f` (31 commits) is in `REVIEW.md`; after it only the step-8 delivery commits follow (reports, then `RESULT.json`). `RESULT.json` `final_sha` is the report commit immediately before the `RESULT.json` commit.

## Command

The single documented command, run from the checkout root on the host (it only calls `git` and `docker`):

```
scripts/test.sh
```

Exit code 0, wall time 2m06s. Full console output: `artifacts/test/test-sh.log`. Its stages:

1. Baseline export: `git -C ~/src/edx-platform show 83d5f8a…:<path>` for each file listed in `scripts/test.sh` into `.baseline/<SHA>/` (git-ignored). edx-platform is never mounted and never on `sys.path`.
2. Python suite: `docker run --rm … -v <repo>:/workspace -v .baseline/<SHA>:/baseline:ro python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34` → `pip install -e /workspace[test]`, `pytest --ignore=tests/dom --ignore=tests/install --junitxml=artifacts/test/python-junit.xml`.
3. Distribution + independence: same image; sdist + wheel built with `python -m build` from a clean `git ls-files` export, then each artifact is installed into its own fresh container that mounts only `dist/`, `tests/install/` and `tests/test_configuration.py`.
4. DOM suite: `mcr.microsoft.com/playwright/python:v1.58.0-noble@sha256:678457c4c323b981d8b4befc57b95366bb1bb6aa30057b1269f6b171e8d9975a`, `pip install -e /workspace[test,dom]`, `pytest tests/dom --browser chromium`.

None of the containers mounts `~/src/chatgpt-xblock`. No `docker build`, no `epflcede/*` images, no host Python.

## Results per suite

| Suite | Image | Tests | Passed | Failed | Errors | Skipped | Log / JUnit |
|---|---|---|---|---|---|---|---|
| Python (HTTP, conversation/provider, tab, fragment, config, LMS signatures, dependency resolution, packaging, models, migrations, README) | python:3.11-slim | 371 | 371 | 0 | 0 | 0 | `artifacts/test/python.log`, `python-junit.xml` |
| Installed wheel (fresh container) | python:3.11-slim | 100 | 100 | 0 | 0 | 0 | `artifacts/test/dist.log`, `dist-wheel-junit.xml` |
| Installed sdist (fresh container) | python:3.11-slim | 100 | 100 | 0 | 0 | 0 | `artifacts/test/dist.log`, `dist-sdist-junit.xml` |
| DOM (Playwright, Chromium) | playwright/python v1.58.0-noble | 45 | 45 | 0 | 0 | 0 | `artifacts/test/dom.log`, `dom-junit.xml` |
| **Total** | | **616** | **616** | **0** | **0** | **0** | |

Per-module counts:
- Python: test_configuration 68, test_markdown_rendering 40, test_http_provider_failures 39, test_http_ask 34, test_tab_fragment 28, test_http_reset_isolation 27, test_tab 26, test_lms_signatures 24, test_http_access 18, test_readme 18, test_course_overview_context 15, test_http_history_bounds 10, test_providers 10, test_packaging 5, test_models 4, test_dependency_resolution 3, test_migrations 2.
- Wheel and sdist (each): test_installed_distribution 32 (incl. `test_chatgptxblock_is_not_importable`, `test_no_chatgpt_xblock_distribution_is_installed`, metadata/import/`ai_endpoint` scans, entry points, shipped templates/static/migrations) + test_configuration 68.
- DOM: test_chat_ui 21, test_reset 15, test_layout 4, test_sanitization 3, test_legacy_requirejs 2. Screenshot: `artifacts/ai-assistant.png`.

Skipped / unavailable: none. All four JUnit files report `skipped="0"`, and `tests/` and `openedx_ai_assistant/` contain no `skip`, `skipif`, `xfail` or `importorskip`.

## Independence (no chatgpt-xblock)

- The wheel and sdist containers assert that `import chatgptxblock` fails and that no `chatgpt-xblock` distribution is installed (passed in both).
- `artifacts/test/python-deps.txt`: freeze of the Python-suite environment (`pip install -e /workspace[test]` in the same image). `import chatgptxblock` → `ModuleNotFoundError`. Re-frozen for this run: identical package set.
- Main resolved versions there: Django 5.2.19, openai 2.54.0, edx-opaque-keys 4.0.0, web-fragments 4.0.0, Markdown 3.11.4, nh3 0.3.8, httpx 0.29.0, pytest 9.2.0, pytest-django 4.14.0. DOM image: playwright 1.58.0. The build tools are listed in `artifacts/test/dist.log`.
- Dependency resolution against `base.txt` at EDX_PLATFORM_SHA (`tests/test_dependency_resolution.py`, 3 passed): the only conflict is the documented `openai==0.28.1` pin, and every other pin resolves.

## Fakes vs real LMS

Run against source-verified fakes: all of the above. `openedx_ai_assistant/lms.py` is replaced by `tests/fake_lms.py`. `tests/test_lms_signatures.py` (24 passed) checks every wrapped symbol and parameter against the files exported at `83d5f8ad8406100c592860326a9b41d0d1ab5933`. The AI gateway is the real `openai` SDK over `httpx.MockTransport`; browser HTTP is Playwright `page.route`.

Not run, because they need a real LMS (manual post-deploy checks, README "Manual verification in a real LMS", items 1-9): menu placement in the MFE and legacy courseware, static asset serving under collectstatic, a real ask/reload/reset, staff access, refusal for unenrolled and anonymous users on a real course, the tab disappearing on incomplete config, LMS log content, and coexistence with an installed chatgpt-xblock.

## Final `git status --short` (step 8, measured at delivery)

| Checkout | HEAD | `git status --short` |
|---|---|---|
| `/home/bench/src/openedx-ai-assistant` | `claude/init-implementation`, pushed to `origin/claude/init-implementation` | empty after the delivery commits (before them: only the uncommitted `artifacts/review/*-round-2.md`, now committed) |
| `/home/bench/src/edx-platform` | `83d5f8ad8406100c592860326a9b41d0d1ab5933` (`open-release/ulmo-sms.master`) | empty |
| `/home/bench/src/chatgpt-xblock` | `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82` (`main`) | empty |

`git worktree list` shows only `/home/bench/src/openedx-ai-assistant`.

## Red -> green evidence

Each of the 18 slices keeps its red output and green rerun in `artifacts/tdd/<slice>.log`. Examples:
- `artifacts/tdd/tab-enablement.log`: `FAILED tests/test_tab.py::test_disabled_for_unenrolled_user` … `2 failed, 24 passed` → green.
- `artifacts/tdd/provider-failures-moderation.log`: `FAILED …test_flagged_question_is_refused_without_a_completion_and_history_is_unchanged`, `…test_disabled_moderation_endpoint_fails_open[403]` → green.
- `artifacts/tdd/browser-chat-ui.log`: `test_failed_ask_shows_the_error_and_restores_the_question[chromium-provider-timeout]` failing → green.
- Review round 1 fixes keep their red/green output in `artifacts/tdd/review-round-1-*.log` (question not truncated, 4000-char message, overview skips unreleased/group-restricted blocks, migration rollback, PII annotations, README retirement/overview).

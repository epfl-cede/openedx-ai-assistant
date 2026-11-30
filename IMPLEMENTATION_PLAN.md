# Implementation plan

Status: architecture only. Fixed baseline: `BASE_SHA=347587b0439c2102dda21ad1444bd49e8e1e2a81`, `EDX_PLATFORM_SHA=83d5f8ad8406100c592860326a9b41d0d1ab5933`, reference XBlock `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82`.

## 1. Boundary and design choices

Build the independent `openedx-ai-assistant` distribution and `openedx_ai_assistant` package in this repository only. `~/src/edx-platform` is a read-only API/signature baseline; `~/src/chatgpt-xblock` is a read-only behavioral reference. No XBlock dependency, import, vendored resolver, unit, runtime, or usage ID is used. The only permitted baseline conflict is `openai>=1,<3` replacing `openai==0.28.1`; baseline `django==5.2.11` remains unchanged.

The codebase-design skill is unavailable. Apply SPEC's smallest-deep-module/best-locality rule directly: configuration validation, conversation persistence, and provider error mapping each live behind one small public interface; HTTP and LMS compatibility remain thin adapters. Do not add provider plugins, settings backends, a generic repository layer, an MFE change, infrastructure, or a rate-limiting subsystem.

## 2. Modules, interfaces, and seams

- `apps.py`: LMS `AppConfig`; `lms.djangoapp` and `PluginURLs` registration, URL regex `^courses/{COURSE_ID_PATTERN}/ai-assistant/`, namespace `ai_assistant`. Packaging also registers `openedx.course_tab: ai_assistant = openedx_ai_assistant.tabs.AIAssistantTab`.
- `tabs.py`: `AIAssistantTab(TabFragmentViewMixin, EnrolledTab)`, title exactly `AI Assistant`, `type=ai_assistant`, `priority=45`, `is_dynamic=True`, generic tab link and `fragment_view_name=openedx_ai_assistant.fragments.AIAssistantFragmentView`. `is_enabled(course,user)` requires the inherited enrolled/staff result and successful configuration. The LMS dynamic collector instantiates the entry point with `{}` and adds it to the menu without persisting it in `course.tabs`; a source-executed regression runs the pinned collector/menu assembly through installed entry-point metadata and verifies exactly one usable generic-route entry on repeated assembly.
- `fragments.py`: `AIAssistantFragmentView.render_to_fragment(request, course_id, **kwargs)` reauthorizes through the LMS adapter, resolves configuration, renders only display-safe course data and same-course endpoint URLs into a `Fragment`, and attaches versioned shipped CSS/JS using `staticfiles_storage.url`. It never returns settings or credentials.
- `configuration.py`: immutable public `CourseConfig` plus `ConfigStatus` (`configured`, `incomplete`, `malformed`); `resolve_course_config(course_key) -> ConfigResult` fetches the course block through `lms.py` and validates only `other_course_settings["ai_assistant"]`. Secrets stay inside this result and provider boundary.
- `lms.py`: the sole import location for LMS symbols listed in section 3. Functions return small values or raise package-neutral access/not-found errors. Tests fake this module, never package application modules.
- `models.py`: `Conversation` and `Message` plus deterministic reversible initial migration. `conversations.py` exposes `get_history(user,course_key)`, `ask(user,course_key,question) -> ChatResult`, and `reset(user,course_key)`; it owns validation, prompt assembly, epochs, persistence, and pruning. A narrow `Provider` protocol is injected by composition, not reimplemented in tests.
- `providers.py`: `OpenAIProvider(config, overview="")`; `moderate(question)` and `complete(messages)`. It owns SDK construction, moderation-first ordering, deterministic response extraction/truncation, and stable package error codes. SDK exceptions/raw bodies never leave it.
- `views.py`, `urls.py`: thin JSON request parsing and result-to-response mapping for `history/`, `ask/`, `reset/`. All call the same course-key/access/configuration gate; POST-only ask/reset and GET-only history retain normal Django CSRF protection.
- `templates/openedx_ai_assistant/assistant.html`, namespaced static JS/CSS and locally shipped, license-documented Markdown renderer/sanitizer assets: accessible fragment and browser state machine. JavaScript is an idempotent IIFE with no RequireJS registration or global initializer; it reads server-rendered endpoint URLs, not provider configuration.
- `tests/settings.py`, fakes, and signature/installation suites: SQLite and adapter fakes only. No real LMS imports in lightweight tests.

## 3. Source-verified LMS adapter list

All pointers are at the pinned SHA. Signature tests parse these sources via `git show` against a read-only mount and assert symbol existence and called parameters; the checkout is never on `sys.path` or in discovery.

| Adapter | Wrapped symbol and source |
| --- | --- |
| `enrolled_tab_base()` / tab base | `EnrolledTab`, `lms/djangoapps/courseware/tabs.py:21-34` (`is_enabled(course,user=None)`) |
| `fragment_tab_base()` | `TabFragmentViewMixin`, `xmodule/tabs.py:246-280` (generic `link_func`, fragment dispatch) |
| `get_authorized_course(user,course_key)` | `get_course_with_access(user,'load',course_key,check_if_enrolled=True)`, `lms/djangoapps/courseware/views/views.py:554-567` and `lms/djangoapps/courseware/courses.py:113-143` |
| `get_course_block(course_key)` | `modulestore().get_course(course_key)`, `lms/djangoapps/courseware/courses.py:83-93` |
| `get_public_course_overview(course_key)` | `CourseOverview.get_from_id(course_id)`, `openedx/core/djangoapps/content/course_overviews/models.py:395-432`; public name/org fields at `:76-78`. Configuration always comes from the course block, never this overview. |
| `get_public_course_structure(course_key)` | course-block public chapter/subsection display names obtained through modulestore, with reference behavior bounded as specified; no unit body/instructor-only content |
| `course_key_field()` | `CourseKeyField(max_length=255,db_index=True)`, `common/djangoapps/course_action_state/models.py:13-16,65-69` |
| `enrolled/staff decision` | inherited `CourseEnrollment.is_enrolled` / `has_access` through `EnrolledTab`; direct source reference `common/djangoapps/student/models/course_enrollment.py:1135-1162` |
| `make_fragment()` | `Fragment`, asset methods demonstrated at `openedx/core/djangoapps/plugin_api/views.py:73-80` |
| `render_fragment_template()` | `render_to_string`, CSRF and fragment pattern at `openedx/features/course_experience/views/course_updates.py:38-66` |
| `static_asset_url(path)` | `staticfiles_storage.url`, `openedx/core/djangoapps/plugin_api/views.py:73-80` |
| URL registration constants | `PluginURLs`, `lms/djangoapps/discussion/apps.py:21-26`; registration activation `lms/envs/common.py:3330-3333` |
| generic page route | `course_tab_view`, `lms/urls.py:735-742`; dispatch/access `lms/djangoapps/courseware/views/views.py:526-604` |

Configuration's course block uses `other_course_settings` (`xmodule/course_block.py:1055-1063`). Dynamic discovery and menu assembly use `_get_dynamic_tabs` / `get_course_tab_list` (`lms/djangoapps/courseware/tabs.py:314-368`); generic lookup uses the same dynamic list (`lms/djangoapps/courseware/views/views.py:542-543`). Dynamic tabs are not persisted, so the default persisted-tab duplicate suppression at `xmodule/tabs.py:411-421` is not a substitute for this path.

## 4. Configuration contract

`resolve_course_config` returns an error result rather than raising learner-visible exceptions. Missing/non-dict section and missing/blank required `base_url` or `model_name` are incomplete. All wrong types (including non-string required values), invalid URL, out-of-range integers, and overlong context are malformed, as required by SPEC section 3. Both disable the tab and produce stable learner-safe HTTP errors; malformed configuration logs only course key and field name, never values.

| Key | Validation / default |
| --- | --- |
| `base_url` | required stripped string; `http`/`https`, host present |
| `model_name` | required stripped nonblank string |
| `api_key` | optional string, default `""`; `your-openai-api-key-here` normalized to empty; never sent as placeholder |
| `max_tokens` | optional `int` excluding `bool`, default `500`, range `1..4000` |
| `context_text` | optional string, stripped, default `You are a helpful teaching assistant. Provide concise, factual answers.`, maximum 4000 characters |
| `include_course_overview` | optional actual boolean, default `True` |

Unknown keys are ignored. Never clamp bad values or fall back to SiteConfiguration, Django settings, environment variables, public OpenAI, or XBlock fields. Sanitized public overview is at most 2500 characters, 30 chapters, 12 subsections/chapter; enrichment failure yields empty context, not request failure. System prompt is `context_text`, optionally followed by `General information about this course:\n<overview>`; it makes no last-unit claim and contains no settings serialization or secret.

## 5. Persistence, bounds, and concurrency

`Conversation`: user FK, indexed `CourseKeyField(max_length=255)`, `generation` positive integer default 1, timestamps; unique `(user,course_key)`. `Message`: conversation FK with cascade, `role` limited to user/assistant, `sequence` positive integer, bounded `TextField`, created timestamp; unique `(conversation,sequence)`, index `(conversation,sequence)`. Store no settings, provider metadata, key, or overview. Delete-conversation rollback is unnecessary; reverse migration drops both additive tables.

- Strip and require question length 1..4000; reject rather than truncate.
- Assistant content must be a string and nonblank; deterministically truncate to 16000 characters before storage. Validate any persisted text against 16000.
- History reads return the last 50 messages in chronological order. Provider input is one system message, the last 20 stored messages at request start, then the new user question. No browser history or other roles enter this payload.
- On ask, transaction 1 gets/creates the conversation, snapshots generation and last 20, then commits. No DB lock or open transaction exists during moderation/completion.
- On success, transaction 2 locks only the conversation row. If generation differs because reset won, discard the late reply and return a stable reset/conflict result. Otherwise allocate the next two sequence numbers under that lock, append exactly the user/assistant pair, and prune to the newest 50 before commit. Concurrent completions serialize briefly, so neither response is lost.
- On any moderation/provider failure, append neither question nor assistant message. Reset locks the row, increments generation, deletes messages atomically; in-flight older completions cannot repopulate history. An empty conversation row is harmless.

## 6. URLs, authorization, and safe responses

| Interface | Method/path | Behavior |
| --- | --- | --- |
| generic LMS page | GET `/courses/<course_id>/tab/ai_assistant/` | platform route plus package fragment access/config checks; authenticated enrolled learner or staff only |
| history | GET package `history/` | same-course authorized/configured user's bounded history |
| ask | POST package `ask/`, JSON `{question}` | validate, moderate, complete, persist; browser history ignored |
| reset | POST package `reset/` | atomically reset only this user/course |

Anonymous, unenrolled, public-course-only, cross-course, incomplete, and malformed direct requests are rejected without revealing settings. Malformed JSON/wrong media type gives safe 400; unauthorized 403 (or platform page's established redirect), missing course 404, configuration conflict 409, flagged input 400, provider failure 502, provider timeout 504; response bodies use stable public codes/messages. Every POST uses CSRF; no blanket exemption. Provider URL comes only from validated course config. Logs and client/template output exclude keys, internal exceptions, raw responses, headers, and settings JSON.

Provider guardrails: `OpenAI(base_url=..., api_key=key_or_empty, timeout=30, max_retries=0)`, configured `model`, bounded `max_tokens`; moderation before completion. Only the explicitly disabled `/moderations` endpoint response fails open, matching the reference's 403 moderation-only branch. Flagged input and all auth/timeout/connection/rate-limit/malformed-response cases return fixed safe errors with no automatic retry.

## 7. Ordered vertical TDD slices

Each slice begins with exactly the listed observable red test, preserves actual failing output in `artifacts/tdd/<slice>.log`, implements the minimum listed target, reruns green and relevant regression tests, then commits/pushes and updates handoff. Tests use independent expected values, HTTP/public interfaces, and fakes only at LMS/provider/SDK boundaries.

1. **Packaging and plugin discovery** — red `tests/test_packaging.py::test_plugin_entry_points_and_independent_metadata`; green minimal `pyproject.toml`, app/tab constants, migration package and asset inclusion rules. Verify wheel/sdist later from artifacts, not host metadata imports.
2. **Advanced-settings validation** — red `tests/test_configuration.py::test_course_section_is_validated_without_unit_settings`; green `configuration.py` and course-block adapter. Continue one-case-at-a-time through the complete schema/default/malformed matrix and secret containment.
3. **Enabled native tab and safe fragment** — red `tests/test_tabs.py::test_enrolled_configured_learner_renders_one_ai_assistant_tab`; green tab/fragment/public overview adapter and template shell. Add anonymous/unenrolled/staff/config-disabled/link/duplicate/persisted-tab cases.
4. **Isolated persistent history and reset** — red `tests/test_conversations.py::test_history_is_scoped_and_reset_wins_over_late_completion`; green models/migration and history/reset/generation transactions. Add last-50, 16000-character storage, concurrent append, and cross-user/course cases through application/HTTP behavior.
5. **Moderated successful multi-turn ask** — red `tests/test_conversations.py::test_ask_moderates_then_sends_bounded_server_history_and_persists_pair`; green conversation ask orchestration and prompt construction. Add question bounds, last-20 ordering, success pair, reset race, failure/no-history, and no-transaction-during-provider tests.
6. **Real OpenAI SDK guardrails and safe failures** — red `tests/test_providers.py::test_sdk_configuration_and_moderation_disabled_fail_open`; green provider adapter and deterministic reply parser. Add exact client args, empty/placeholder key, no retry, timeout/tokens, flagged, auth/timeout/rate/connection/malformed mappings and secret/redaction tests.
7. **Authorized course-scoped HTTP API** — red `tests/test_views.py::test_direct_history_requires_enrollment_and_valid_course_configuration`; green thin URLs/views/gate and fragment URLs. Complete methods, CSRF, JSON, all roles, public/cross-course/config states, stable statuses, persistence verified by later HTTP requests.
8. **Legacy accessible browser conversation** — red Playwright `tests/browser/test_assistant.py::test_history_send_failure_reload_and_reset_using_shipped_assets`; green final template, JS/CSS and renderer/sanitizer. Add empty/bubbles/loading/one-flight/recoverable-question/Enter/Shift+Enter/new-conversation confirm-cancel, accessible live regions, escaping/Markdown/URL sanitization, RequireJS smoke, responsive layout and `artifacts/assistant.png`.
9. **Installation, dependency resolution, and operations** — red `tests/test_distribution.py::test_wheel_and_sdist_install_independently_and_resolve_only_openai_conflict`; green package-data/build/test scripts and independence scanner. Fresh containers assert forbidden import fails, run imports/config/entry points, scan sources/metadata/assets/migrations, and resolve against pinned `base.txt`.
10. **Full verification and release documents** — red final matrix/spec audit checklist (missing artifacts or inaccurate claims fail); green `README.md`, license notice, `.gitignore`, migration/deploy/rollback docs, `TEST_RESULTS.md`, evidence, and final container run. This is completion evidence, not feature scope.

## 8. Requirement-to-code/test mapping

| SPEC requirement | Code | Public tests |
| --- | --- | --- |
| 2 native tab/title/priority/generic route/no duplicate | `apps.py`, `tabs.py`, `fragments.py` | packaging, tabs/fragment and route tests, slices 1/3 |
| 2 authorization and config visibility | `lms.py`, `tabs.py`, `views.py` | anonymous/unenrolled/staff/public/cross-course direct tests, 3/7 |
| 2 persistent isolated multi-turn/history/reset | models, migration, `conversations.py` | conversation and later-request tests, 4/5/7 |
| 2 safe reference-like UX/legacy/assets | template, JS/CSS/vendor | Playwright including RequireJS and malicious payloads, 8 |
| 2 provider guardrails/public overview/no unit claim | `providers.py`, overview/context orchestration | ordering/payload/errors/context tests, 5/6 |
| 3 course-only schema/defaults/errors | `configuration.py` | full schema matrix, placeholder key, no-unit-source test, 2 |
| 4 exact question/reply/history/payload/token/context bounds | configuration/conversations/provider | independent boundary values 0/1/4000/4001, 16000, 50, 20, tokens and overview counts, 2/5/6 |
| 5 Python 3.11/Django 5.2/openai only conflict | `pyproject.toml`, resolver test | pinned dry-run report and fresh installs, 9 |
| 6 deep boundaries/deep conversation and concurrency | modules in section 2 | public fake-boundary tests and concurrent completion/reset tests, 2–7 |
| 8 adapter/signature/fake contract | `lms.py`, `tests/test_lms_signatures.py` | source parse at pinned SHA; no LMS `sys.path`, all suites |
| 8 TDD and one-command Docker | scripts, `artifacts/tdd`, Make target | clean-checkout single command and retained red/green logs |
| 8 browser DOM and screenshot | shipped browser files/tests | real template/assets mocked HTTP and committed screenshot, 8 |
| 8 wheel/sdist independence | package metadata/build config/scanner | fresh containers, forbidden-import/dependency scans, 9 |
| 9 isolation and negative matrix | access, conversation, provider/UI | named coverage in slices 3–9; no skipped acceptance cases |
| 10 CSRF/secrets/sanitization/accessibility | views/template/provider redaction | CSRF client, recursive artifact/log scans, DOM/a11y keyboard tests |
| 10 deterministic reversible migration | models/initial migration | migration apply/rollback and schema/constraint checks |
| 10 installation/config/rollback docs | README/license/gitignore | documentation checklist and clean install/migrate procedures |
| 11 delivery evidence | TEST_RESULTS, PR_BODY, RESULT (delivery phase) | final evidence audit; never claim real-LMS execution |

## 9. Docker verification and environment limits

Ship `make test` as the only required entry point. It runs from a clean checkout, mounts it at `/workspace`, uses no custom image or build, and executes approximately:

```sh
docker run --rm -v "$PWD:/workspace" -v "$HOME/src/edx-platform:/edx-platform:ro" \
  -w /workspace -e EDX_PLATFORM_SHA=83d5f8ad8406100c592860326a9b41d0d1ab5933 \
  python:3.11-slim sh -c 'pip install -e ".[test]" && python -m build && pytest'
docker run --rm -v "$PWD:/workspace" -w /workspace \
  mcr.microsoft.com/playwright/python:v1.51.0-noble \
  sh -c 'pip install -e ".[test]" && pytest tests/browser'
```

The delivered script pins/records actual image digests and dependency versions, selects Playwright Chromium, and makes the distribution fresh-install checks part of the first command. The XBlock checkout is never mounted. Edx source is used only by signature tests. No skipped test counts as acceptance proof.

Automated coverage uses source-verified fakes, SQLite, fake provider/HTTP, and Playwright; it is not a live Ulmo LMS test. Host Python and direct host language tooling are not evidence. Real LMS plugin discovery, Studio Advanced Settings rendering, generic tab shell styling, enrollment/roles, migration/restart, and browser operation require the documented manual post-deploy checklist and must be recorded as not run unless separately observed.

## 10. Install, migrate, deploy, rollback, security, review

1. Install the built wheel in the LMS Python 3.11 environment; explicitly upgrade to bounded OpenAI 1.x/2.x and document replacement of the baseline 0.28.1 conflict and potential coexistence impact. No XBlock install or MFE rebuild is needed.
2. Confirm `openedx_ai_assistant.apps` appears through package entry points, run LMS migrations, collect static assets if required by operations, and restart LMS. Configure the copyable Advanced Settings JSON; tab appears only to eligible users after valid configuration.
3. Verify a configured enrolled learner and staff member, an unenrolled rejection, ask/reload/reset, logs/secrets, provider behavior, migration state, and old XBlock behavior manually on a real LMS.
4. Roll back application to the previous release and restart; the additive unused tables may remain. If schema removal is specifically required, first stop the release using it, take a backup, then reverse the initial migration and verify no newer migration depends on it. Rolling back code does not automatically restore the conflicting global OpenAI pin; operators must assess/revert that environment change explicitly.

README records all defaults/limits, malformed-setting fixes, security assumptions, network/provider requirements, optional infrastructure rate limiting, migration and rollback, and the lack of real-LMS automation. Migrations contain no secrets. Static vendor licenses and project license decision are committed; caches, build artifacts, environment state, raw provider data, and credentials remain ignored/uncommitted except the required final screenshot and evidence logs.

Review/delivery follows PROMPT: sequential vertical implementation, full verification, parallel standards/spec reviews, red-first fixes and full rerun, maximum 3 fix rounds. Final reports include actual commands/digests/counts/red-green excerpts, all three checkout SHAs/statuses, final commits, source-fake versus manual distinctions, and distribution scans. `PR_BODY.md` states migration/OpenAI merge danger up front and lists configuration, rollback, independence, limitations, and screenshot evidence. Any acceptance-changing fix receives a fresh spec review.

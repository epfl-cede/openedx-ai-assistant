# AGENT_HANDOFF

Cross-subagent state file for the autonomous `openedx-ai-assistant` run.

## Workspace

- Checkout path: `/home/bench/src/openedx-ai-assistant`
- Branch: `deepseek/init-implementation`
- HEAD: `ac9f1d9` (slice 19 page fragment green)
- Remote: `git@github.com:epfl-cede/openedx-ai-assistant.git`
- Hostname: `staging-bench-deepseek`

## Reference pins

- BASE_SHA: `347587b0439c2102dda21ad1444bd49e8e1e2a81`
- EDX_PLATFORM_SHA: `83d5f8ad8406100c592860326a9b41d0d1ab5933` (branch `open-release/ulmo-sms.master`, clean)
- chatgpt-xblock SHA: `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82` (clean)
- Django pin (base.txt @ EDX_PLATFORM_SHA): `django==5.2.11`
- openai pin (same file): `openai==0.28.1` (plugin declares `openai>=1,<3`, documented conflict)

## Plan

`IMPLEMENTATION_PLAN.md` is the build contract. Full `lms.py` adapter list + `file:line` pointers: §2.4. Settings schema: §3. Limits + concurrency strategy: §4. URL/access map: §5. TDD slices: §6. Test matrix + env limits: §7. Non-goals + install/migrate/rollback: §8.

## Slices (from IMPLEMENTATION_PLAN.md §6)

- Completed: 1 (packaging: 10/10 tests green; red evidence `artifacts/tdd/slice-01.log`), 2 (lms seam: 15/15 tests green; red evidence `artifacts/tdd/slice-02.log`), 3 (config: 37/37 tests green; red evidence `artifacts/tdd/slice-03.log`), 4 (tab attrs + entry-point discovery: 55/55 tests green; red evidence `artifacts/tdd/slice-04.log`), 5 (tab enablement matrix: 71/71 tests green; red evidence `artifacts/tdd/slice-05.log`), 6 (persistence: 78/78 tests green; red evidence `artifacts/tdd/slice-06.log`), 7 (conversation history: 80/80 tests green; red evidence `artifacts/tdd/slice-07.log`), 8 (provider client: 90/90 tests green; red evidence `artifacts/tdd/slice-08.log`), 9 (chat happy path: 93/93 tests green; red evidence `artifacts/tdd/slice-09.log`), 10 (provider failure: 96/96 tests green; red evidence `artifacts/tdd/slice-10.log`), 11 (moderation: 102/102 tests green; red evidence `artifacts/tdd/slice-11.log`), 12 (prompt/context: 106/106 tests green; red evidence `artifacts/tdd/slice-12.log`), 13 (limits: 118/118 tests green; red evidence `artifacts/tdd/slice-13.log`), 14 (concurrency: 119/119 tests green; red evidence `artifacts/tdd/slice-14.log`), 15 (ask endpoint: 134/134 tests green; red evidence `artifacts/tdd/slice-15.log`), 16 (history endpoint: 144/144 tests green; red evidence `artifacts/tdd/slice-16.log`), 17 (reset endpoint: 156/156 tests green; red evidence `artifacts/tdd/slice-17.log`), 18 (isolation: 161/161 tests green; red evidence `artifacts/tdd/slice-18.log`), 19 (page fragment: 169/169 tests green; red evidence `artifacts/tdd/slice-19.log`).
- Pending: 20..28 (DOM render → DOM ask → DOM reset → legacy smoke → wheel/sdist → independence scan → deps → security → docs).

## Interfaces / seams summary

- `lms.py` is the ONLY module importing edx-platform; tests inject fake edx modules via `sys.modules` before import. Signature test verifies fakes against `EDX_PLATFORM_SHA`.
- `access.py` owns the single authz rule (authenticated + enrolled-or-staff + course match) used by `fragments.py` and `views.py`.
- `configuration.py`: pure `validate_ai_assistant(raw)` + `resolve(course_key)` (via `lms.get_course`).
- `conversations.py`: `chat/history/reset` application interface; `providers.py`: OpenAI adapter + moderation + error mapping.
- Persistence: `Conversation` head (unique `user+course_key`, `next_seq`) + `ConversationMessage` (unique `user+course_key+seq`). Concurrency = two-phase persist under commit-only `select_for_update`; no lock across provider call.
- Package-owned URLs: `courses/<course_key>/ai_assistant/{history,ask,reset}/`; generic page is platform `course_tab_view` + our `AIAssistantFragmentView`.

## Fix rounds

- Round: 0 / 3

## Logs

- `artifacts/tdd/slice-01.log`: slice 1 red evidence (10 failed before implementation). Slice 1 green: 10 passed via `scripts/test.sh`.
- `artifacts/tdd/slice-02.log`: slice 2 red evidence (`ModuleNotFoundError: openedx_ai_assistant.lms`). Slice 2 green: 15 passed via `scripts/test.sh`. Signature test parses pinned fixtures at `tests/fixtures/edx_platform/` (never on `sys.path`); `scripts/test.sh` passes `EDX_PLATFORM_SHA` explicitly.
- `artifacts/tdd/slice-03.log`: slice 3 red evidence (`ModuleNotFoundError: openedx_ai_assistant.configuration`). Slice 3 green: 37 passed via `scripts/test.sh`.
- `artifacts/tdd/slice-04.log`: slice 4 red evidence (tab attributes missing + not a subclass of the `lms.py` adapters). Slice 4 green: 55 passed via `scripts/test.sh`.
- `artifacts/tdd/slice-05.log`: slice 5 red evidence (`AIAssistantTab.is_enabled` inherited the always-True fake; 14 matrix cases failed). Slice 5 green: 71 passed via `scripts/test.sh`.
- `artifacts/tdd/slice-06.log`: slice 6 red evidence (`ModuleNotFoundError: openedx_ai_assistant.models`). Slice 6 green: 78 passed via `scripts/test.sh`. Adds `pytest-django>=4.11` (test extra) + `DJANGO_SETTINGS_MODULE` ini option; test settings now also install `django.contrib.contenttypes`/`auth` for the user FK.
- `artifacts/tdd/slice-07.log`: slice 7 red evidence (`ModuleNotFoundError: openedx_ai_assistant.conversations`). Slice 7 green: 80 passed via `scripts/test.sh`.
- `artifacts/tdd/slice-08.log`: slice 8 red evidence (`ModuleNotFoundError: openedx_ai_assistant.providers`). Slice 8 green: 90 passed via `scripts/test.sh`. `providers.AssistantProvider` builds `openai.OpenAI(base_url, api_key or "EMPTY", timeout=30, max_retries=0)`; `complete()` forwards `model`/`messages`/`max_tokens`. No network (fake + real SDK construction only).
- `artifacts/tdd/slice-09.log`: slice 9 red evidence (`ImportError: cannot import name 'chat' from openedx_ai_assistant.conversations`). Slice 9 green: 93 passed via `scripts/test.sh`. `conversations.chat(user, course_key, question, provider=...)` runs `moderate` before `complete` (both outside any DB transaction) and persists exactly the user+assistant messages with strictly increasing `seq` via `get_or_create` + `select_for_update` inside a short atomic block. `providers.complete()` now maps the SDK response to assistant text.
- `artifacts/tdd/slice-10.log`: slice 10 red evidence (`ImportError: cannot import name 'PROVIDER_ERROR_MESSAGE' from openedx_ai_assistant.providers`). Slice 10 green: 96 passed via `scripts/test.sh`. `providers.ProviderError`/`PROVIDER_ERROR_MESSAGE` + `to_provider_error()` are the stable boundary; `providers.complete()` and `conversations.chat()` collapse any provider/SDK failure to that fixed learner-safe error (`raise ... from None`) and persist nothing, leaving `history()` unchanged and the question repeatable.
- `artifacts/tdd/slice-11.log`: slice 11 red evidence (`ImportError: cannot import name 'FLAGGED_INPUT_MESSAGE' from openedx_ai_assistant.providers`). Slice 11 green: 102 passed via `scripts/test.sh`. `providers.moderate()` calls `client.moderations.create(input=text)`; flagged input raises `FlaggedInputError` (specific blocked message, no completion/persistence); the disabled `/moderations` endpoint fails open (reference `chatgptxblock.py` moderation block: HTTP 403 "passthrough disabled" → `openai.PermissionDeniedError`); every other moderation failure (auth/timeout/connection/rate-limit/malformed) → stable `ProviderError`. Ported fail-open condition: `chatgptxblock.py:555-569` (`except AuthenticationError` → explicit error, `except Exception` → pass; comment at `:555-557` identifies the disabled signal as HTTP 403), narrowed per SPEC section 9 so only that 403 disabled signal fails open.
- `artifacts/tdd/slice-12.log`: slice 12 red evidence (`TypeError: chat() got an unexpected keyword argument 'configuration'`). Slice 12 green: 106 passed via `scripts/test.sh`. `conversations.chat(user, course_key, question, provider, configuration)` builds the provider payload: teaching-assistant `system` (`configuration.context_text`), optional public course-overview `system` (`include_course_overview` true → title + description from `lms.get_course_overview_with_access` + chapter/subsection outline ported from the reference `_course_structure` via `lms.get_course`), stored history, then the new user question. Only `system`/`user`/`assistant` roles; overview caps (2500 chars / 30 chapters / 12 subsections) applied as reference constants; overview failures are optional enrichment. The prompt never includes API key / provider URL / settings JSON and never claims "last unit viewed".
- `artifacts/tdd/slice-13.log`: slice 13 red evidence (`ImportError: cannot import name 'InvalidQuestionError' from openedx_ai_assistant.conversations`). Slice 13 green: 118 passed via `scripts/test.sh`. `conversations.validate_question` rejects blank/whitespace-only and >4000 (after strip) questions with `InvalidQuestionError` before moderation/completion/persistence (never truncated); assistant replies are truncated to 16000 chars deterministically before storage (return value matches stored text); `_trim_history` keeps the last 50 stored messages per `(user, course_key)`; the provider payload is system prompt → last 20 stored history messages → new question; course-overview caps (2500 chars / 30 chapters / 12 subsections) are asserted through the public `chat` interface. `max_tokens`/`context_text` bounds were already enforced in slices 3/8.
- `artifacts/tdd/slice-14.log`: slice 14 red evidence (`OperationalError: database table is locked`; concurrent `chat` lost one worker to SQLite table-lock contention). Slice 14 green: 119 passed via `scripts/test.sh`. `tests/test_concurrency.py` drives two threads with a `threading.Barrier` + slow fake provider that blocks inside `complete()`; both threads persist both messages (4 rows), `seq` is exactly 1,2,3,4 with no duplicates, and the provider observes `connection.in_atomic_block is False`. Test settings now use a real temp-file SQLite test DB with `transaction_mode="IMMEDIATE"` (the SQLite equivalent of the commit-phase `select_for_update` lock) so the write race serializes deterministically.
- `artifacts/tdd/slice-15.log`: slice 15 red evidence (`ImportError: cannot import name 'COURSE_KEY_PATTERN' from openedx_ai_assistant.apps`). Slice 15 green: 134 passed via `scripts/test.sh`. Adds `access.py` (`authorize`/`is_enrolled_or_staff`), `urls.py` (`ask/`), `views.py` (`ask`), `configuration.resolve(course_key)` (via `lms.get_course`), and `apps.py` PluginURLs registration with the local `COURSE_KEY_PATTERN` literal. Test settings now add `ROOT_URLCONF=tests.urls` + a minimal session/CSRF/auth middleware chain + `django.contrib.sessions` for the test client. `tests/test_ask.py` covers anonymous/unenrolled/cross-course 404, learner/staff success, malformed JSON / missing / non-string / blank / oversized 400, CSRF 403, provider failure 502 (stable message), and incomplete/malformed configuration.
- `artifacts/tdd/slice-16.log`: slice 16 red evidence (7 `test_history.py` failures: missing `history/` route returned 404 for enrolled/staff/isolation/empty-history/CSRF/405 cases). Slice 16 green: 144 passed via `scripts/test.sh`. Adds `urls.py` (`history/`) + `views.history` (`@require_GET`, `access.authorize`, then `conversations.history` only; request body ignored). `tests/test_history.py` covers anonymous/unenrolled/cross-course 404, learner/staff success, ascending server-side `{messages:[{role,content}]}`, empty history, and isolation over HTTP: learner A never reads learner B and course A history never leaks into course B (asserted via later GET responses, not model inspection).
- `artifacts/tdd/slice-17.log`: slice 17 red evidence (6 `test_reset.py` failures: missing `reset/` route returned 404 for enrolled/staff/isolation/empty-history/CSRF/405 cases + `ImportError: cannot import name 'reset' from openedx_ai_assistant.conversations`). Slice 17 green: 156 passed via `scripts/test.sh`.
- `artifacts/tdd/slice-18.log`: slice 18 red evidence (5 `test_isolation.py` collection failures: `ModuleNotFoundError: tests.fake_openai`, the endpoint-observable provider-config capture seam the tests require). Slice 18 green: 161 passed via `scripts/test.sh`.
- `artifacts/tdd/slice-19.log`: slice 19 red evidence (`ModuleNotFoundError: No module named 'openedx_ai_assistant.fragments'`; 1 `test_fragment.py` collection error). Slice 19 green: 169 passed via `scripts/test.sh` (8 new `test_fragment.py` tests). Adds `tests/test_isolation.py` + `tests/fake_openai.py` (captures each `OpenAI(base_url=...)` and completion `model` per ask). All cross-course/cross-user isolation assertions pass against the existing `views.py`/`conversations.py`/`configuration.py`; no product isolation leak needed fixing. Adds `urls.py` (`reset/`) + `views.reset` (`@require_POST`, `access.authorize`, then `conversations.reset`, returns `{"reset": true}`) + `conversations.reset` (atomic delete of messages then head row for exactly `(user, course_key)`). `tests/test_reset.py` covers anonymous/unenrolled/cross-course 404, learner/staff success, CSRF 403, 405, reset→empty-history over HTTP, and isolation (other user/course unaffected via later GETs). `tests/test_conversations_reset.py` covers head-row delete + scoped reset + fresh chat starting at seq 1.

## Known limitations

- Real-LMS integration, real modulestore/enrollment/staff checks, and real provider/gateway network are out of scope (manual post-deploy check only). Never claimed as run.

## Next action

Implementation slice 20 (PROMPT.md step 3): DOM render — real shipped HTML/JS/CSS renders initial history + empty state; user/assistant bubbles; user text escaped; assistant Markdown sanitized (DOMPurify + marked).

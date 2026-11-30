# AGENT_HANDOFF

## State
- Checkout: `/home/bench/src/openedx-ai-assistant` (origin `git@github.com:epfl-cede/openedx-ai-assistant.git`)
- Host: `staging-bench-claude`; branch: `claude/init-implementation` (created from BASE_SHA, no worktrees)
- HEAD: slice-12 commit; check `git log --oneline -1`
- BASE_SHA: `347587b0439c2102dda21ad1444bd49e8e1e2a81` (master; PROMPT.md + SPEC.md committed, tree clean)
- EDX_PLATFORM_SHA: `83d5f8ad8406100c592860326a9b41d0d1ab5933`, branch `open-release/ulmo-sms.master`, status_clean: true. Read via `git -C ~/src/edx-platform show <SHA>:<path>`.
- chatgpt-xblock HEAD: `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82` (branch `main`), status_clean: true
- Pins (`requirements/edx/base.txt`): `django==5.2.11` (:173), `openai==0.28.1` (:820). Others: edx-django-utils 8.0.1, edx-opaque-keys[django] 3.0.0, web-fragments 3.1.0.

## Integration findings (edx-platform @ EDX_PLATFORM_SHA; details in `artifacts/recon.md`)
- Tab entry points: `setup.py:65-85`; manager `openedx/core/lib/course_tabs.py:10-46`.
- `CourseTab` `xmodule/tabs.py:24` (`is_enabled(cls, course, user=None)` :103); `TabFragmentViewMixin` `xmodule/tabs.py:246-293` (generic `course_tab_view` link :256-270; `render_to_fragment(request, course, **kw)` -> `fragment_view.render_to_fragment(request, course_id=str(course.id))` :288-292).
- `EnrolledTab.is_enabled` `lms/djangoapps/courseware/tabs.py:21-28`; dynamic tabs `_get_dynamic_tabs` :354-368; menu `get_course_tab_list` :319-351; MFE uses it (`course_home_api/course_metadata/serializers.py:27-29`).
- Route `lms/urls.py:735-743`; `CourseTabView` `lms/djangoapps/courseware/views/views.py:526-715` (`get_course_with_access(...,'load')` :539, `course.tabs + _get_dynamic_tabs` :542, `handle_exceptions` :630). Persisted tab entries skip `is_enabled` -> fragment must re-check auth + config.
- `EdxFragmentView` `openedx/core/djangoapps/plugin_api/views.py:19` (`add_fragment_resource_urls` :67).
- Plugin AppConfig pattern `openedx/core/djangoapps/zendesk_proxy/apps.py:13-41`; `ProjectType.LMS='lms.djangoapp'` `openedx/core/djangoapps/plugins/constants.py:21`; wiring `lms/envs/common.py:3330-3333`, `lms/urls.py:999`.
- `has_access` `lms/djangoapps/courseware/access.py:126`; `CourseEnrollment.is_enrolled` `common/djangoapps/student/models/course_enrollment.py:897`; roles `common/djangoapps/student/roles.py:209,348,365`.
- `modulestore()` `xmodule/modulestore/django.py:331`; `get_course(course_key, depth=0, **kw)` `xmodule/modulestore/mixed.py:403`; `other_course_settings` `xmodule/course_block.py:1055` (Studio needs `ENABLE_OTHER_COURSE_SETTINGS`, `cms/djangoapps/models/settings/course_metadata.py:109`).
- `CourseOverview` `openedx/core/djangoapps/content/course_overviews/models.py:45` (`get_from_id` :397); `DEFAULT_START_DATE` `xmodule/course_metadata_utils.py:17`.
- `CourseKeyField`: `opaque_keys.edx.django.models` (e.g. `lms/djangoapps/support/models.py:9`).
- Static/templates: `AppDirectoriesFinder` `lms/envs/common.py:1511-1517`; app-dir Django templates via `MakoAppDirectoriesLoader` `lms/envs/common.py:860-886`. RequireJS undefine shim `lms/envs/common.py:1553-1554`; vendor marked/DOMPurify in the reference are UMD (AMD-sensitive).
- Reference behaviour: `chatgptxblock/ai_endpoint.py:19-106`, `chatgptxblock/chatgptxblock.py:17-73,260-391,457-664`, `static/js/src/chatgptxblock.js`, `static/html/chatgptxblock.html` (see recon "Decisions to settle in step 2").

## Architecture (step 2; full contract in `IMPLEMENTATION_PLAN.md`)
- Interfaces: `configuration.parse_assistant_settings(other_course_settings) -> AssistantConfig` (pure; raises `ConfigurationError(kind=incomplete|malformed)`); `access.assistant_config_for(user, course)` / `access.authorize(user, course_id) -> CourseAccess` (single auth rule = platform `EnrolledTab.is_enabled` + config); `errors.AssistantError(code)` + one code->(status,message) table; `conversations.history/ask/reset`; `providers.reply(config, messages)`; `course_overview.course_overview(course_key)`; `rendering.render_markdown(text)`; `tabs.AiAssistantTab`; `fragments.AiAssistantFragmentView`.
- Seams: (1) `openedx_ai_assistant.lms` (only edx-platform importer: `EnrolledTab`, `TabFragmentViewMixin`, `get_course`, `get_about_html`) replaced in tests by `tests/fake_lms.py` via `sys.modules`, verified against `.baseline/<SHA>/` exports; (2) AI gateway = real `openai` SDK over `httpx.MockTransport` (`tests/fake_gateway.py`, tests substitute `providers.OpenAI` with a partial binding `http_client`); (3) browser HTTP = Playwright `page.route`.
- Key decisions: server-side Markdown (markdown+nh3, no vendored JS); moderation fails open only on 403/404/405/501; append-only messages + `reset_count` epoch, provider call outside transactions (`non_atomic_requests`, LMS has `ATOMIC_REQUESTS=True`); fragment re-authorizes (Http404); overview from modulestore, staff-only/hidden blocks skipped; AGPL-3.0; `codebase-design` skill not found on VM (principles applied manually).
- Single test command: `scripts/test.sh` (python:3.11-slim + mcr.microsoft.com/playwright/python:v1.58.0-noble).

## Slices
- Completed: 1 packaging-registration (`scripts/test.sh`: 5 passed, 0 failed, 0 skipped; red/green in `artifacts/tdd/packaging-registration.log`)
- Completed: 2 dependency-resolution (`scripts/test.sh`: 8 passed, 0 failed, 0 skipped; stage-1 base.txt export added; red/green + mutation check in `artifacts/tdd/dependency-resolution.log`; resolver needs PyPI network from the container)
- Completed: 3 configuration-validation (`scripts/test.sh`: 76 passed, 0 failed, 0 skipped; `openedx_ai_assistant/configuration.py` + `tests/test_configuration.py` (68 cases); red/green in `artifacts/tdd/configuration-validation.log`; decisions recorded in plan "Slice 3 implementation notes")
- Completed: 4 lms-adapters-signature (`scripts/test.sh`: 98 passed, 0 failed, 0 skipped; `openedx_ai_assistant/lms.py`, `tests/fake_lms.py`, `tests/conftest.py` (fake installed via `sys.modules`), `tests/test_lms_signatures.py` (22 cases, AST over 15 exported baseline files); red/mutation/green in `artifacts/tdd/lms-adapters-signature.log`; notes in plan "Slice 4 implementation notes")
- Completed: 5 tab-enablement (`scripts/test.sh`: 124 passed, 0 failed, 0 skipped; `openedx_ai_assistant/{tabs,access,errors}.py`, `tests/test_tab.py` (26 cases via the `openedx.course_tab` entry point); red/mutation/green in `artifacts/tdd/tab-enablement.log`; notes in plan "Slice 5 implementation notes"; `tdd` skill not found on VM, strict red->green applied)
- Completed: 6 history-endpoint-access (`scripts/test.sh`: 143 passed, 0 failed, 0 skipped; `openedx_ai_assistant/{models,views,conversations}.py`, `migrations/0001_initial.py`, `urls.py` history route, `access.authorize`, `errors` `not_found`; `tests/test_http_access.py` (18 cases), `tests/test_migrations.py`, `tests/urls.py` (real `get_plugin_url_patterns`); red/mutation/green in `artifacts/tdd/history-endpoint-access.log`; notes in plan "Slice 6 implementation notes")
- Completed: 7 ask-persists-history (`scripts/test.sh`: 176 passed, 0 failed, 0 skipped; `conversations.ask`, `providers.reply` (minimal: completion only), `views.ask` + `ask/` route, `errors` invalid_request/question_blank/question_too_long; `tests/test_http_ask.py` (33 cases), `tests/fake_gateway.py`, `gateway` fixture in `tests/conftest.py`; red/mutation/green in `artifacts/tdd/ask-persists-history.log`; notes in plan "Slice 7 implementation notes")
- Completed: 8 provider-client-config (`scripts/test.sh`: 186 passed, 0 failed, 0 skipped; `providers.reply` adds `EMPTY` key, timeout 30, `max_retries` 0, `max_tokens`, temperature 0.5, moderation request (result not yet acted on); `tests/test_providers.py` (10 cases), `tests/fake_gateway.py` `/moderations` + `queue_completion_status`; red/mutation/green in `artifacts/tdd/provider-client-config.log`; notes in plan "Slice 8 implementation notes")
- Completed: 9 provider-failures-moderation (`scripts/test.sh`: 225 passed, 0 failed, 0 skipped; `providers.reply` maps flagged -> `content_flagged` 422, moderation 403/404/405/501 fail open, 401/timeout/connection/429/other status/empty or invalid body -> `provider_*`; `errors` rows added; failure log in `conversations.ask` (code + course only); httpx request-URL log suppressed during gateway calls; `tests/test_http_provider_failures.py` (39 cases); red/mutation/green in `artifacts/tdd/provider-failures-moderation.log`; notes in plan "Slice 9 implementation notes")
- Completed: 10 history-and-payload-bounds (`scripts/test.sh`: 235 passed, 0 failed, 0 skipped; `conversations.ask` payload = system + newest 20 stored + question, answer stored as first 16000 chars, trim to newest 50 in the append transaction; `conversations.history` returns all stored rows (trim is the single bound); `tests/test_http_history_bounds.py` (10 cases); red/mutation/green in `artifacts/tdd/history-and-payload-bounds.log`; notes in plan "Slice 10 implementation notes")
- Completed: 11 course-overview-context (`scripts/test.sh`: 251 passed, 0 failed, 0 skipped; `openedx_ai_assistant/course_overview.py` (heading, dates w/o 2030 sentinel, about description/instructors, public structure; 2500/30/12 + 200/120/500 caps; staff-only/hidden skipped; Django-cached 3600 s / empty 60 s), `conversations._system_prompt`; `tests/test_course_overview_context.py` (14 cases), fake `FakeBlock` + course date fields, signature checks for those fields and `DEFAULT_START_DATE`; red/mutation/green in `artifacts/tdd/course-overview-context.log`; notes in plan "Slice 11 implementation notes"; open review question: release dates / cohort restrictions not filtered, as in the reference)
- Completed: 12 reset-isolation-concurrency (`scripts/test.sh`: 278 passed, 0 failed, 0 skipped; `conversations.reset` + `reset_count` epoch check in `ask` under `select_for_update` (`conversation_reset` 409), `views.reset` + `reset/` route, `views.ask` `non_atomic_requests`; `tests/test_http_reset_isolation.py` (27 cases, concurrency via in-flight gateway callables in transactional tests), `tests/fake_gateway.py` callable completion entries; red/mutation/green in `artifacts/tdd/reset-isolation-concurrency.log`; notes in plan "Slice 12 implementation notes")
- Pending (in order): 13 assistant-markdown-rendering, 14 tab-fragment-page, 15 browser-chat-ui, 16 browser-reset-sanitize-legacy, 17 dist-install-independence, 18 operator-docs
- Fix round: 0/3

## Logs / artifacts
- `artifacts/recon.md` (step 1 reconnaissance)
- `artifacts/tdd/<slice>.log` (red/green per slice); `artifacts/test/python.log`, `python-junit.xml` (last `scripts/test.sh` run)
- Push: slices 11-12 pushed with the same workaround (see below). Slice 10 commits pushed to origin/claude/init-implementation (see `git log`); failures: 0 final. Slice 10: two `git push` attempts hung on the ssh-agent socket (`SSH_AUTH_SOCK`); works with `SSH_AUTH_SOCK= GIT_SSH_COMMAND="ssh -o BatchMode=yes -o IdentitiesOnly=yes -i ~/.ssh/id_ed25519" git push -u origin claude/init-implementation`.
- No git identity is configured on this VM; commit with `git -c user.name=cede-bench-claude -c user.email=cede-bench-claude commit ...` (do not change git config).

## Known limitations
- Real-LMS integration is not runnable here (manual post-deploy check).
- DEBUG-level `openai`/`httpcore` logging names the gateway URL and payloads (operator-controlled; INFO is clean; README note due in slice 18).

## Next action
step 3: implement slice 13 assistant-markdown-rendering (history/ask assistant messages carry sanitized `html`; user messages none)

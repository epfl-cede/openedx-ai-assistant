# IMPLEMENTATION_PLAN — `openedx-ai-assistant`

Status: step-2 plan (approved direction for step 3). Update this file whenever implementation changes the approach.
Spec: `SPEC.md` (sections cited as §N). Recon: `artifacts/recon.md`.

Design method: the `codebase-design` skill was **not found** on this VM (searched `find / -name SKILL.md`; only `pi-subagents`/`council-mode` exist). Applied its principles directly: deep modules behind small interfaces, one owner per concept, seams only at external boundaries (edx-platform, AI gateway HTTP, browser HTTP), smallest compliant option recorded where several comply.

## 1. Repository / package boundary

| item | value |
|---|---|
| Target repo | `~/src/openedx-ai-assistant`, branch `claude/init-implementation`, `BASE_SHA=347587b0439c2102dda21ad1444bd49e8e1e2a81` |
| Distribution / package | `openedx-ai-assistant` / `openedx_ai_assistant` |
| Platform baseline (read-only) | `~/src/edx-platform` @ `EDX_PLATFORM_SHA=83d5f8ad8406100c592860326a9b41d0d1ab5933` (`open-release/ulmo-sms.master`); read only via `git -C ~/src/edx-platform show $EDX_PLATFORM_SHA:<path>` |
| Behaviour reference (read-only) | `~/src/chatgpt-xblock` @ `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82`; never imported, vendored, copied, mounted in containers, or declared as a dependency |
| Pins at baseline (`requirements/edx/base.txt`) | `django==5.2.11` (:173), `openai==0.28.1` (:820), `edx-opaque-keys[django]==3.0.0` (:503), `web-fragments==3.1.0` (:1250), `markdown==3.9` (:758), `nh3==0.3.1` (:795), `httpx==0.28.1` (:663), `edx-django-utils==8.0.1` (:452) |
| License | **AGPL-3.0** (Open edX ecosystem norm; LICENSE file added in slice 1) |

Only this package's own modules are written. No edits to edx-platform URLs/settings, no MFE changes, no deployment changes.

## 2. Modules and public interfaces

```text
openedx_ai_assistant/
  __init__.py          # version only; no Django/LMS imports
  apps.py              # AppConfig + plugin_app (string literals; no edx_django_utils/openedx import)
  configuration.py     # PURE: parse other_course_settings["ai_assistant"] -> AssistantConfig | ConfigurationError
  errors.py            # AssistantError(code) + the single code -> (HTTP status, learner-safe message) table
  access.py            # the one authorization rule (tab, fragment, views all use it)
  tabs.py              # AiAssistantTab (openedx.course_tab entry point)
  fragments.py         # AiAssistantFragmentView (web_fragments FragmentView) -> page fragment
  urls.py, views.py    # thin JSON endpoints: history / ask / reset
  conversations.py     # application interface: history(), ask(), reset(); prompt building; persistence + concurrency
  course_overview.py   # public course facts for the system prompt (reference algorithm, own code), Django-cached
  providers.py         # OpenAI SDK adapter: client construction, moderation, completion, exception -> error code
  rendering.py         # assistant Markdown -> sanitized HTML (markdown + nh3)
  lms.py               # the ONLY module importing edx-platform; thin adapters (section 3)
  models.py, migrations/0001_initial.py
  templates/openedx_ai_assistant/assistant.html
  static/openedx_ai_assistant/assistant.js, assistant.css
tests/
  settings.py, urls.py, conftest.py   # SQLite, ATOMIC_REQUESTS=True (LMS parity), fake lms installed
  fake_lms.py                         # source-verified fakes of lms.py
  fake_gateway.py                     # httpx.MockTransport AI gateway (moderations + chat/completions)
  dom/                                # Playwright suite
  install/                            # installed-dist smoke tests (run without the source tree)
scripts/test.sh                       # THE single documented test command
```

Interfaces (names are the contract; signatures may gain keyword-only test-irrelevant details only with a plan update):

- `configuration.py` (no Django, no LMS import)
  - `AssistantConfig` frozen dataclass: `base_url: str, model_name: str, api_key: str (repr=False), max_tokens: int, context_text: str, include_course_overview: bool`.
  - `ConfigurationError(Exception)` with `kind in {"incomplete", "malformed"}` and `field` (key name only, never the value).
  - `parse_assistant_settings(other_course_settings) -> AssistantConfig` (raises `ConfigurationError`).
  - Constants: `SETTINGS_KEY="ai_assistant"`, `PLACEHOLDER_API_KEY="your-openai-api-key-here"`, defaults.
- `errors.py`: `AssistantError(code)` with `.code`, `.status`, `.message`; `ERRORS: dict[code, (status, message)]` (section 6).
- `access.py`
  - `assistant_config_for(user, course) -> AssistantConfig`; raises `AssistantError("authentication_required"|"forbidden"|"not_configured"|"misconfigured")`. Membership rule = `lms.EnrolledTab.is_enabled(course, user=user)` (platform rule: authenticated and (enrolled or `has_access(user,'staff',...)`)), then `parse_assistant_settings(course.other_course_settings)`.
  - `authorize(user, course_id: str) -> CourseAccess(course_key, course, config)`; adds `not_found` for an unparsable key or a missing course (`lms.get_course`). Order: key -> authenticated -> course exists -> member -> configuration (non-members never learn configuration state).
- `tabs.AiAssistantTab(lms.TabFragmentViewMixin, lms.EnrolledTab)`: `type="ai_assistant"`, `title=gettext_noop("AI Assistant")`, `priority=45`, `is_dynamic=True`, `is_default=False`, `view_name=None` (generic `course_tab_view` link), `fragment_view_name="openedx_ai_assistant.fragments.AiAssistantFragmentView"`; `is_enabled(cls, course, user=None)` = `access.assistant_config_for` succeeds.
- `fragments.AiAssistantFragmentView.render_to_fragment(request, course_id=None, **kwargs) -> Fragment`: calls `access.authorize`; any `AssistantError` -> `Http404` (re-raised by `CourseTabView.handle_exceptions`, views.py:635). Renders the template with endpoint URLs, CSRF token, limits, course display name (auto-escaped), overview-disclaimer flag; adds CSS/JS via `staticfiles_storage.url`.
- `conversations.py`
  - `ChatMessage(role, content)`.
  - `history(user, course_key) -> list[ChatMessage]` (oldest first, at most 50).
  - `ask(user, course_key, config, question: str) -> tuple[ChatMessage, ChatMessage]` (the stored question and assistant message; changed in slice 7); raises `AssistantError` (`question_blank`, `question_too_long`, `content_flagged`, `provider_*`, `conversation_reset`).
  - `reset(user, course_key) -> None`.
- `providers.py`: `reply(config, messages: list[dict]) -> str` — builds `OpenAI(api_key=key or "EMPTY", base_url=config.base_url, timeout=30.0, max_retries=0)`, moderates the last user message, completes with `model`, `messages`, `max_tokens`, `temperature=0.5` (reference default); returns stripped non-empty content or raises `AssistantError`.
- `course_overview.course_overview(course_key) -> str` (<= 2500 chars, "" on any failure).
- `rendering.render_markdown(text) -> str` (sanitized HTML).
- `views.py`: `history(request, course_id)`, `ask(request, course_id)`, `reset(request, course_id)`; JSON in/out; map `AssistantError` via `errors.ERRORS`.

## 3. `lms.py` adapters (each wraps one edx-platform symbol; `file:line` @ `EDX_PLATFORM_SHA`)

| adapter in `lms.py` | wraps | baseline location | called as |
|---|---|---|---|
| `EnrolledTab` (re-export, base class + membership rule) | `lms.djangoapps.courseware.tabs.EnrolledTab` | `lms/djangoapps/courseware/tabs.py:21` (`is_enabled(cls, course, user=None)` :25-28) | `EnrolledTab.is_enabled(course, user=user)` |
| `TabFragmentViewMixin` (re-export, base class) | `xmodule.tabs.TabFragmentViewMixin` | `xmodule/tabs.py:246` (`__init__(self, tab_dict)` :252, `link_func` :256-270, `render_to_fragment(self, request, course, **kwargs)` :288-292) | subclassed |
| `get_course(course_key, depth=0)` -> block or `None` | `xmodule.modulestore.django.modulestore().get_course` | `xmodule/modulestore/django.py:331`; `xmodule/modulestore/mixed.py:403` `get_course(self, course_key, depth=0, **kwargs)` | config (depth 0), overview (depth 2) |
| `get_about_html(course_key, section)` -> str (`""` if missing) | `modulestore().get_item(course_key.make_usage_key("about", section))` + `ItemNotFoundError` | `xmodule/modulestore/mixed.py:252` `get_item(self, usage_key, depth=0, **kwargs)`; `xmodule/modulestore/exceptions.py:6` | overview description/instructors |

Platform contracts relied on but not wrapped (verified by the signature test, section 9): `_get_dynamic_tabs` instantiates `tab_type({})` and calls `is_enabled(course, user=user)` (`lms/djangoapps/courseware/tabs.py:354-368`); `course_tab_view` URL name (`lms/urls.py:735-743`); `CourseTabView.render_to_fragment` -> `tab.render_to_fragment(request, course, **kwargs)` (`lms/djangoapps/courseware/views/views.py:700-705`); `handle_exceptions` re-raises `Http404` (:630-635); `other_course_settings = Dict(` (`xmodule/course_block.py:1055`); `DEFAULT_START_DATE = datetime(2030, 1, 1, tzinfo=utc)` (`xmodule/course_metadata_utils.py:17`, ported as a package constant); `ProjectType.LMS = 'lms.djangoapp'` (`openedx/core/djangoapps/plugins/constants.py:21`); `ATOMIC_REQUESTS: True` (`openedx/envs/common.py:1488`).

Not edx-platform (real libraries, used directly, installed in tests): `opaque_keys.edx.keys.CourseKey`, `opaque_keys.edx.django.models.CourseKeyField` (edx-opaque-keys; not the deprecated platform wrapper `openedx/core/djangoapps/xmodule_django/models.py:67-74`), `web_fragments.fragment.Fragment` / `web_fragments.views.FragmentView`, `openai`, `markdown`, `nh3`.

Decisions:
- **D1 `lms.py` imports edx-platform at module top** and is imported only (lazily or at module top) by `access.py`, `tabs.py`, `course_overview.py`. `__init__.py`, `apps.py`, `configuration.py`, `errors.py`, `rendering.py` never import it, so packaging metadata and non-Django tests work without the LMS.
- **D2 Test seam = whole-module substitution.** `tests/conftest.py` registers `tests/fake_lms.py` as `sys.modules["openedx_ai_assistant.lms"]` (and the package attribute) before any package module imports it. `fake_lms` exposes exactly the same public names with baseline signatures: `EnrolledTab` (baseline body over an in-memory enrollment/staff registry), `TabFragmentViewMixin` (baseline `link_func`/`url_slug`/`fragment_view`/`render_to_fragment`), `get_course`, `get_about_html`, plus test helpers (`add_course`, `enroll`, `make_staff`, `reset`) and `FakeCourse`/`FakeBlock` (`display_name`, `children`/`get_children()`, `visible_to_staff_only`, `hide_from_toc`, dates, `self_paced`, `other_course_settings`, `id`).
- **D3 Membership is the platform's own `EnrolledTab.is_enabled`** (no re-implementation, no extra `has_access`/`CourseEnrollment` adapters). One authorization rule in `access.py`, used by tab, fragment, and every endpoint.
- **D4 Fragment base = `web_fragments.views.FragmentView`** (public lib) instead of `EdxFragmentView`: `TabFragmentViewMixin` only needs `render_to_fragment(request, course_id=...)`; avoids one more platform symbol.

## 4. Settings schema (§3) — `configuration.parse_assistant_settings`

Input: `course.other_course_settings` (any value). Section = `["ai_assistant"]`.

| key | type | rule | default |
|---|---|---|---|
| `base_url` | str | required; strip; nonblank; scheme `http`/`https` with a host (else malformed) | — |
| `model_name` | str | required; strip; nonblank | — |
| `api_key` | str | optional; strip; `your-openai-api-key-here` -> `""` | `""` |
| `max_tokens` | int, `bool` rejected | `1..4000` | `500` |
| `context_text` | str | strip; `<= 4000` chars | `"You are a helpful teaching assistant. Provide concise, factual answers."` |
| `include_course_overview` | bool | — | `true` |

- `other_course_settings` not a dict, section missing, section not a dict, `base_url`/`model_name` missing, `None`, or blank -> `ConfigurationError(kind="incomplete")` -> tab disabled, endpoints `not_configured`.
- Wrong type (incl. non-string `base_url`/`model_name`, bool `max_tokens`, non-bool `include_course_overview`) or out-of-range/invalid URL/oversized `context_text` -> `kind="malformed"` -> tab disabled, endpoints `misconfigured`; README lists each fix. Never clamp.
- Blank `context_text` after strip -> default (decision: blank means "not set").
- Unknown keys ignored. No SiteConfiguration/Django settings/env/public-OpenAI fallback. No XBlock unit field is read.
- `api_key` never appears in `repr`, logs, templates, JSON, or errors.

## 5. Conversation schema, limits (§4), concurrency

Models (`app_label="openedx_ai_assistant"`, `default_auto_field=BigAutoField`):

```python
class Conversation(models.Model):           # one row per (user, course_key)
    user = ForeignKey(AUTH_USER_MODEL, on_delete=CASCADE, related_name="+")
    course_key = CourseKeyField(max_length=255, db_index=True)
    reset_count = PositiveIntegerField(default=0)   # epoch; bumped by reset
    created = DateTimeField(auto_now_add=True); modified = DateTimeField(auto_now=True)
    Meta.constraints = [UniqueConstraint(fields=["user", "course_key"], name="openedx_ai_assistant_unique_user_course")]

class Message(models.Model):                # append-only
    conversation = ForeignKey(Conversation, on_delete=CASCADE, related_name="messages")
    role = CharField(max_length=16, choices=[("user", "user"), ("assistant", "assistant")])
    content = TextField()
    created = DateTimeField(auto_now_add=True)
    Meta.ordering = ["id"]
```

Migration `0001_initial` is generated by `makemigrations`, additive (two new tables), reversible (`migrate openedx_ai_assistant zero` drops them). A test asserts `makemigrations --check --dry-run` reports no changes. No API key or config is stored.

Limits (constants in `conversations.py` unless noted; each has a test):

| limit | value | enforcement |
|---|---|---|
| provider timeout / retries | 30 s / 0 | `providers.py` client kwargs |
| question | 1..4000 chars after strip | reject `question_blank` / `question_too_long`; never truncate |
| stored message | <= 16000 chars | assistant reply `content[:16000]` before storage (user <= 4000 already) |
| stored history | last 50 messages per (user, course) | trim inside the append transaction |
| provider payload | 1 system message + last 20 stored messages + new question | built from DB rows only; roles `system`/`user`/`assistant` |
| max_tokens | config, 1..4000, default 500 | configuration + provider kwarg |
| context_text | <= 4000 chars | configuration |
| course overview | <= 2500 chars, 30 chapters, 12 subsections/chapter, about item <= 500 | `course_overview.py` |

System message (single): `config.context_text`, plus — when `include_course_overview` and non-empty — `"\n\nGeneral information about this course:\n" + overview`. No page/unit context and no claim about the last unit viewed. Never settings JSON or credentials.

Concurrency strategy (append-only rows + epoch check; §6):
1. `history`: plain read (no lock).
2. `ask`: (a) validate question; (b) `Conversation.objects.get_or_create(user, course_key)` (unique constraint resolves creation races) -> snapshot `epoch = reset_count` and the last 20 messages; (c) provider call **outside any transaction** — views are `@transaction.non_atomic_requests` because the LMS sets `ATOMIC_REQUESTS=True` (test settings mirror this); (d) short `transaction.atomic()`: `select_for_update` the conversation row; if `reset_count != epoch` -> `conversation_reset` (409), nothing stored; else insert user + assistant rows and delete rows beyond the newest 50.
3. `reset`: `transaction.atomic()`: `select_for_update`, delete messages, `reset_count += 1`.
Result: concurrent asks never lose a newer reply (inserts, not overwrites; pairs inserted atomically under the row lock so they stay adjacent by id); a reply that finishes after a reset is not resurrected into the new conversation; no lock is held across the provider call. Tests: two interleaved asks both persisted; reset during an in-flight ask -> 409 and empty history; provider fake asserts `connection.in_atomic_block is False` (transactional test).

## 6. URL and access-control map

| route | method | owner | auth |
|---|---|---|---|
| `/courses/<course_id>/tab/ai_assistant/` | GET | platform `CourseTabView` (`lms/urls.py:735-743`) -> `AiAssistantTab.render_to_fragment` -> `AiAssistantFragmentView` | platform `get_course_with_access(...,'load')` **plus** `access.authorize` in the fragment (Http404 if not member/not configured; covers persisted tab entries that skip `is_enabled`) |
| `/ai_assistant/courses/<course_id>/history/` | GET | `views.history` | `access.authorize` |
| `/ai_assistant/courses/<course_id>/ask/` | POST JSON `{"question": str}` | `views.ask` | `access.authorize`, CSRF (middleware, no exemption) |
| `/ai_assistant/courses/<course_id>/reset/` | POST | `views.reset` | `access.authorize`, CSRF |

`apps.py` `plugin_app = {"url_config": {"lms.djangoapp": {"namespace": "openedx_ai_assistant", "regex": r"^ai_assistant/", "relative_path": "urls"}}}`; `course_id` pattern `[^/]+` parsed with `CourseKey.from_string` (deprecated slash keys unsupported; documented). Wrong method -> 405. URLs never carry provider data; the provider URL comes only from course settings.

Responses: message JSON `{"role": "user"|"assistant", "content": str}` plus `"html"` (sanitized) for assistant messages. `history` -> `{"messages": [...]}`; `ask` -> `{"question": msg, "answer": msg}`; `reset` -> `{"messages": []}`. Errors -> `{"error": {"code", "message"}}` from `errors.ERRORS`:

| code | status | learner message |
|---|---|---|
| authentication_required | 401 | Please sign in to use the AI Assistant. |
| forbidden | 403 | You do not have access to the AI Assistant for this course. |
| not_found | 404 | Course not found. |
| not_configured | 503 | The AI Assistant is not configured for this course yet. |
| misconfigured | 503 | The AI Assistant is unavailable because of a course configuration problem. Please contact the course team. |
| invalid_request | 400 | The request could not be understood. |
| question_blank | 400 | Please enter a question. |
| question_too_long | 400 | Your question is too long. Please use at most 4000 characters. |
| content_flagged | 422 | Your question may contain disallowed content. Please revise your question. |
| provider_auth | 502 | The AI service rejected the course's credentials. Please contact the course team. |
| provider_timeout | 504 | The AI service did not respond within 30 seconds. Please try again. |
| provider_unreachable | 503 | Could not reach the AI service. Please try again later. |
| provider_rate_limited | 429 | The AI service is receiving too many requests right now. Please wait a moment and try again. |
| provider_bad_response | 502 | The AI service returned an empty or invalid response. Please try again. |
| provider_error | 502 | Something went wrong while contacting the AI service. Please try again. |
| conversation_reset | 409 | The conversation was reset while this answer was being prepared. Please ask again. |

Logging: `log.warning("openedx_ai_assistant provider failure code=%s course=%s", code, course_key)` — never exception text, class, URL, key, headers, or bodies (SDK messages can embed URLs/bodies).

## 7. Recon open questions — resolved

1. **Moderation fail-open scope.** Fail open only when the gateway signals the endpoint is disabled/absent: `openai.APIStatusError` with status in `{403, 404, 405, 501}` (`PermissionDeniedError`, `NotFoundError`, …; the reference comment cites 403). Every other moderation failure maps like completion failures: 401 -> `provider_auth`, timeout -> `provider_timeout`, connection -> `provider_unreachable`, 429 -> `provider_rate_limited`, missing/empty `results` or invalid body -> `provider_bad_response`, anything else -> `provider_error`. Flagged -> `content_flagged`, nothing persisted, no fabricated assistant message. Rationale: §2 narrows the reference's blanket `except Exception: pass`.
2. **Safe error strings.** Fixed table in section 6, owned by `errors.py`; no exception text ever reaches a response or log. Client JS fetch timeout = **75 s** (moderation 30 s + completion 30 s + margin) so the server's 30 s mapping is what the learner sees.
3. **Course overview source.** Reference algorithm, own code, over the **modulestore course block** (`lms.get_course(key, depth=2)`) and about items (`lms.get_about_html` for `short_description`, `instructor`) — no `CourseOverview` adapter (one data source, fewer adapters). Public data only: chapters/subsections with `visible_to_staff_only` or `hide_from_toc` are skipped (with their children); no unit content, no settings. Default-start sentinel ported as constant. Cached in Django cache per course: 3600 s, empty result 60 s (reference TTLs), key `openedx_ai_assistant:course-overview:<course_key>`.
4. **Markdown/sanitizer under legacy RequireJS.** Render **server-side**: `rendering.render_markdown` = `markdown` (3.x) -> `nh3.clean` with an explicit tag/attribute allowlist, URL schemes `http`/`https`/`mailto`, `rel="noopener noreferrer nofollow"`. Both libraries are already pinned in `base.txt` (no new conflict). JS inserts only server `html` for assistant messages and uses `textContent` for user text. No vendored JS, no UMD/AMD hazard, no third-party JS licensing. Rationale: smallest option, removes the RequireJS failure mode instead of working around it; sanitizer tested in Python and in the DOM suite with real renderer output.
5. **Fragment-level authorization.** `AiAssistantFragmentView.render_to_fragment` re-runs `access.authorize` and raises `Http404` on any denial (incl. incomplete/malformed configuration), because `CourseTabView` does not re-check `is_enabled` for persisted tab entries and public courses pass its `load` check. For a disabled *dynamic* tab the platform itself fails (`tab=None` -> error page); this is platform behaviour, documented, and never renders the assistant.

Other recorded decisions:
- `temperature=0.5` fixed (reference default; not a course setting).
- One system message (context + overview).
- Fixed UI disclaimer: "Responses are generated by an AI model and may be inaccurate…"; mentions course information (name, dates, description, instructors, structure) only when `include_course_overview` is true; never mentions the current page.
- `is_default=False` so CMS never persists the tab into new courses (`cms/djangoapps/contentstore/views/course.py:1276`).
- No duplicate entry: the only `openedx.course_tab` `ai_assistant` registration is ours; chatgpt-xblock registers no tab.
- Studio visibility of Advanced Settings "Other Course Settings" needs `FEATURES['ENABLE_OTHER_COURSE_SETTINGS']` (`cms/djangoapps/models/settings/course_metadata.py:109`) — README operator step.
- Template is a plain Django template (`{% load i18n %}`, `{% trans %}`), loaded through the LMS app-directory loader (`lms/envs/common.py:860-886`); CSRF token passed via `data-csrf-token` from `render_to_string(..., request=request)`; JS sends `X-CSRFToken`. No inline script; JS self-initialises on `.openedx-ai-assistant[data-history-url]` roots. No translations shipped.

## 8. Packaging

`pyproject.toml` (setuptools):
- `requires-python = ">=3.11"`; dependencies: `Django>=5.2,<6.0`, `openai>=1,<3`, `edx-opaque-keys[django]>=2.5`, `web-fragments>=2.0`, `Markdown>=3.4`, `nh3>=0.2.14`.
- Extra `test`: `pytest`, `pytest-django`, `edx-django-utils` (real plugin discovery check), `build`.
- Entry points: `openedx.course_tab: ai_assistant = openedx_ai_assistant.tabs:AiAssistantTab`; `lms.djangoapp: openedx_ai_assistant = openedx_ai_assistant.apps:OpenedxAiAssistantConfig`.
- Package data: `templates/**/*`, `static/**/*`; migrations are a Python subpackage. `MANIFEST.in` for sdist (tests, README, LICENSE, scripts).
- `.gitignore`: caches, `build/`, `dist/`, `*.egg-info`, `.baseline/`, `.cache/`, `.venv`.
- Documented exception (§5): `openai>=1,<3` conflicts with `openai==0.28.1`; README gives the upgrade step (`pip install -U "openai>=1,<3"`, as swissmooc-tutor already does for the XBlock).

## 9. Test environment, matrix, single command

Single command: **`scripts/test.sh`** (exit non-zero on any failure; writes `artifacts/test/*.xml|log`). Env: `EDX_PLATFORM_DIR` (default `~/src/edx-platform`), `EDX_PLATFORM_SHA` (default `83d5f8ad…`). Containers run as the host uid with `HOME=/tmp`, checkout mounted at `/workspace`, venvs in `/tmp`.

Stages:
1. **Baseline export (host, git only):** `git -C $EDX_PLATFORM_DIR show $SHA:<path>` for every file the signature test needs + `requirements/edx/base.txt` -> `.baseline/<SHA>/` (gitignored; mounted read-only at `/baseline`). Never put on `sys.path`.
2. **Python suite** (`python:3.11-slim`, tag + digest recorded): `pip install -e '/workspace[test]'`; `pytest` with `DJANGO_SETTINGS_MODULE=tests.settings`, `EDX_PLATFORM_BASELINE=/baseline`, `EDX_PLATFORM_SHA`. Covers seams 1–3, signature verification, migrations check, dependency resolution (`pip install --dry-run --ignore-installed --report` of `/workspace` with `-c` constraints from base.txt: passes with the `openai` line removed, fails naming only `openai` with it). Signature/resolution tests **fail** (never skip) when inputs are missing.
3. **Distribution + independence** (`python:3.11-slim`): build wheel + sdist into `dist/`; then for each artifact a **fresh** container that mounts only `dist/` and `tests/install/`: install, assert `import chatgptxblock` raises `ModuleNotFoundError`, import modules that need no LMS, run configuration tests, check entry points via `importlib.metadata`, assert archives contain templates/static/migrations; scan metadata + shipped + test source for `chatgpt-xblock`/`chatgptxblock` dependencies/imports and for a copied `ai_endpoint.py`.
4. **DOM suite** (`mcr.microsoft.com/playwright/python:v1.58.0-noble`, pip `playwright==1.58.0` matching the tag; tag + digest recorded): install `.[test]` + `pytest-playwright`; render the real fragment (Django test settings + fake lms) and serve it with the real static files; mock `/ai_assistant/...` with `page.route`, using payloads produced by the real `rendering.render_markdown`. Legacy smoke: page loads RequireJS 2.3.7 (version from edx-platform `package.json:87`, fetched from the npm registry with a pinned sha256, cached in `.cache/`) and the baseline `RequireJS-namespace-undefine.js` before plugin assets; asserts no console errors. Screenshot -> `artifacts/ai-assistant.png` (committed).

Test matrix (§9) -> slices: configured learner/staff enabled tab (S5, S14); anonymous/unenrolled/incomplete/malformed disabled (S5); direct unauthorized page/chat/history/reset incl. public course (S6, S7, S12, S14); learner A/B and course A/B isolation (S12); input bounds (S7, S10); missing base_url/model_name, empty/placeholder key (S3, S8); reset confirm/cancel/reload (S12, S16); success persists exactly two messages, failures add none (S7, S9); moderation fail-open/flagged/error mapping (S9); bounded history/payload roles (S10); course prompt public data, no credentials (S11); escaping/sanitization (S13, S15, S16); course-only config, no XBlock (S3, S17); dist contents (S17); signature check (S4); dependency resolution (S2).

Environment limitations: no real LMS/MySQL/MongoDB; edx-platform behaviour is represented by source-verified fakes; real-LMS rendering, static collection (`collectstatic`), Mako/Django template loading inside LMS, and MFE menu display are **manual post-deploy checks** (README + `TEST_RESULTS.md`), never claimed as run.

## 10. Ordered vertical TDD slices

Each slice: one fresh subagent; red output saved to `artifacts/tdd/<slice>.log`; commit + push; handoff updated. Tests exercise only public seams (§8); fakes only for `lms.py` and the AI gateway HTTP transport.

| # | slice | observable behaviour / first failing test | minimal target files |
|---|---|---|---|
| 1 | `packaging-registration` | `tests/test_packaging.py`: installed metadata exposes `openedx.course_tab: ai_assistant -> openedx_ai_assistant.tabs:AiAssistantTab` and `lms.djangoapp` -> AppConfig whose `plugin_app` URL config is discovered by real `edx_django_utils.plugins.get_plugin_url_patterns("lms.djangoapp")`; no `chatgpt` in `Requires-Dist`. Bootstraps `scripts/test.sh` (stage 2), `tests/settings.py`, `conftest.py`, `.gitignore`, LICENSE. Acceptance: `scripts/test.sh` green. The tab entry point is asserted by its target string only; `tabs.py` itself lands in slice 5 (no stub). `urls.py` starts with an empty `urlpatterns`. | `pyproject.toml`, `openedx_ai_assistant/{__init__,apps,urls}.py`, `tests/*`, `scripts/test.sh` |
| 2 | `dependency-resolution` | `tests/test_dependency_resolution.py`: resolver report against base.txt shows `openai` as the only conflict. Adds stage-1 base.txt export. | `tests/`, `scripts/test.sh` |
| 3 | `configuration-validation` | `tests/test_configuration.py` (no Django): full example parses; defaults; placeholder/empty key -> `""`; each incomplete and malformed case (bool max_tokens, 0/4001, bad scheme, no host, oversized context, non-dict section) raises the right `kind`; unknown keys ignored; `repr` hides key. | `configuration.py` |
| 4 | `lms-adapters-signature` | `tests/test_lms_signatures.py`: every `from … import …` in `lms.py` resolves in baseline files; wrapped signatures and platform contracts of section 3 match; `fake_lms` public names/signatures equal `lms.py`'s. | `lms.py`, `tests/fake_lms.py`, `scripts/test.sh` stage 1 |
| 5 | `tab-enablement` | `tests/test_tab.py`: tab attributes (title, type, priority 45, dynamic, not default, link via `course_tab_view`); `is_enabled` true for enrolled learner and staff with complete config; false for anonymous, unenrolled, incomplete, malformed. | `tabs.py`, `access.py`, `errors.py` |
| 6 | `history-endpoint-access` | `tests/test_http_access.py`: GET history -> 200 `{"messages": []}` for learner/staff; 401 anonymous, 403 unenrolled (also on a public course), 404 bad key/unknown course, 503 not_configured/misconfigured; POST -> 405. | `models.py`, `migrations/0001_initial.py`, `views.py`, `urls.py`, `conversations.history` |
| 7 | `ask-persists-history` | `tests/test_http_ask.py` with `tests/fake_gateway.py`: POST ask -> answer; later history returns exactly the user+assistant pair; CSRF enforced (`enforce_csrf_checks=True`); malformed JSON / non-string question -> 400; blank/whitespace -> `question_blank`; 4001 chars -> `question_too_long` (4000 accepted); unauthorized asks rejected. Includes `makemigrations --check`. | `conversations.ask`, `providers.reply`, `views.ask` |
| 8 | `provider-client-config` | `tests/test_providers.py`: through the fake gateway, requests go to `<base_url>/moderations` then `/chat/completions` with model, `max_tokens`, messages; client timeout 30, `max_retries` 0 (one request on 500); empty and placeholder key send `Bearer EMPTY`; real key sent only in the Authorization header. | `providers.py` |
| 9 | `provider-failures-moderation` | flagged -> 422 and history unchanged; moderation 403/404 -> fail open (answer returned); 401/timeout/connection/429/500/empty choices/blank content/invalid JSON on moderation or completion -> stable codes; responses + captured logs contain no key, base_url, exception text. | `providers.py`, `errors.py` |
| 10 | `history-and-payload-bounds` | after 30 exchanges history has 50 messages (newest kept); provider payload = 1 system + 20 + question, roles only system/user/assistant; assistant reply 20000 chars stored as first 16000; system message = context_text. | `conversations.py` |
| 11 | `course-overview-context` | system message contains heading, dates (sentinel omitted), description/instructors, structure; respects 2500/30/12 caps; skips staff-only/hidden blocks; omitted when `include_course_overview=false`; never contains api_key/base_url/settings JSON. | `course_overview.py`, `lms.get_about_html` use |
| 12 | `reset-isolation-concurrency` | POST reset -> empty history; learner B / course B never see A's history and cannot reset it; reset during in-flight ask -> 409, history empty; two interleaved asks both persisted; provider called with `in_atomic_block False` under `ATOMIC_REQUESTS`. | `conversations.reset`, `views.reset` |
| 13 | `assistant-markdown-rendering` | history/ask assistant messages carry `html`: Markdown rendered; `<script>`, `onerror`, `javascript:` / `data:` URLs removed; user messages have no `html` field. | `rendering.py`, `views.py` |
| 14 | `tab-fragment-page` | `tab.render_to_fragment(request, course)` returns fragment with root data attributes (endpoint URLs, CSRF token, max length), CSS/JS URLs, escaped course name, labelled textarea/buttons; denied/unconfigured -> `Http404`; HTML contains no key/base_url/model/settings JSON. | `fragments.py`, template, empty static stubs |
| 15 | `browser-chat-ui` | Playwright: empty state; history rendered; ask success appends bubbles; one request at a time (controls disabled, "Thinking…" status); failure shows error (role=alert) and restores question; Enter sends, Shift+Enter newline; user HTML shown as text. Adds `scripts/test.sh` stage 4. | `assistant.js`, `assistant.css`, `tests/dom/` |
| 16 | `browser-reset-sanitize-legacy` | reset confirm clears, cancel keeps; real-renderer malicious payload inert; RequireJS-first page has no console errors; transcript scrolls without runaway height; screenshot saved. | `assistant.js`, `assistant.css`, `tests/dom/`, `artifacts/ai-assistant.png` |
| 17 | `dist-install-independence` | stage 3: wheel/sdist contents (templates, static, migrations); fresh-container install without XBlock; `import chatgptxblock` fails; config tests + entry points pass from the installed dist; forbidden-dependency scan. | `MANIFEST.in`, `tests/install/`, `scripts/test.sh` |
| 18 | `operator-docs` | `tests/test_readme.py`: README's Advanced Settings JSON parses via `parse_assistant_settings`; README states openai upgrade, migrations, rollback, `ENABLE_OTHER_COURSE_SETTINGS`, no XBlock/MFE requirement, manual real-LMS checks; no XBlock install instruction. | `README.md` |

Slice 1 implementation notes (recorded decisions):
- `tests/settings.py` lists the app as `"openedx_ai_assistant"` (Django auto-selects the single `OpenedxAiAssistantConfig`); the LMS itself adds `openedx_ai_assistant.apps.OpenedxAiAssistantConfig` via `get_plugin_apps`, which `tests/test_packaging.py` asserts with the real `edx_django_utils`.
- Test extra pins `edx-django-utils==8.0.1` (the `base.txt` pin) so plugin discovery is exercised with the LMS version.
- `tests/conftest.py` is not created in slice 1 (nothing to configure yet); it lands with `fake_lms` in slice 4. `ROOT_URLCONF`/`tests/urls.py` land with the first endpoint (slice 6).
- `scripts/test.sh` pins `python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34`, caches pip downloads in `.cache/pip` (gitignored), writes `artifacts/test/python.log` and `python-junit.xml`.
- LICENSE = verbatim AGPL-3.0 text (taken from edx-platform `LICENSE` at `EDX_PLATFORM_SHA`).

Slice 2 implementation notes (recorded decisions):
- `scripts/test.sh` stage 1 exports `BASELINE_FILES` (currently `requirements/edx/base.txt`; slice 4 appends signature sources) with `git show $EDX_PLATFORM_SHA:<path>` into `.baseline/<SHA>/`, mounted read-only at `/baseline` (`EDX_PLATFORM_BASELINE`, `EDX_PLATFORM_SHA` passed to the container).
- `tests/test_dependency_resolution.py` resolves only the **runtime** dependencies of `/workspace` (the LMS install), not the `test` extra. `base.txt` is turned into a constraints file by stripping extras (pip constraints forbid them; e.g. `edx-opaque-keys[django]`, `httpx[http2]`); any line that is not `name[extras]==version [; marker]` fails the test.
- Resolution uses the live PyPI index from the container (cached in `.cache/pip`); no network -> the test fails, never skips.
- pip reports one conflict at a time, so "only `openai`" is proven by two runs: all pins -> conflict causes name only `openai` (`openai==0.28.1` constraint); `openai` pin removed -> success with every resolved package on its `base.txt` version (direct deps asserted against the recorded pins) and `openai` 1.x/2.x.

Slice 3 implementation notes (recorded decisions):
- `null` for an **optional** key (`api_key`, `max_tokens`, `context_text`, `include_course_overview`) means "not set" -> default, consistent with required keys where `null` counts as missing (incomplete). Any other wrong type is malformed.
- A non-object `other_course_settings` or `ai_assistant` section (incl. `null`) is incomplete with `field="ai_assistant"`; an empty section reports `field="base_url"`.
- Check order: section -> `base_url` present/string -> `model_name` present/string -> `base_url` scheme/host -> `api_key` -> `max_tokens` -> `context_text` -> `include_course_overview`; the first failure is raised.
- `api_key` is stripped before the placeholder comparison (reference `_clean_key`). `base_url` is kept as given after strip (no trailing-slash normalisation); scheme check is case-insensitive.
- `ConfigurationError` message is `"<kind> ai_assistant course setting: <field>"` (never the value). `tests/test_configuration.py` also asserts, in a subprocess, that importing `configuration` loads no `django`/LMS/`openedx_ai_assistant.lms` module.

Slice 4 implementation notes (recorded decisions):
- `lms.py` exports `__all__ = [EnrolledTab, TabFragmentViewMixin, get_about_html, get_course]`; `get_about_html` returns the about item's `data` (raw HTML, like the reference) or `""` on `ItemNotFoundError`; `get_course` relies on `MixedModuleStore.get_course` returning `None` for a missing course (asserted on the baseline AST).
- `tests/test_lms_signatures.py` never imports edx-platform: it parses the stage-1 export with `ast`. Checks: lms.py imports exactly the four planned `(module, name)` pairs and each is a top-level definition in the baseline; every `modulestore()` / `modulestore().<method>(...)` call in lms.py binds to the baseline `inspect.Signature` (LMS `MODULESTORE` engine asserted to be `MixedModuleStore`); fake public names/signatures equal lms.py's.
- `fake_lms` fidelity is enforced structurally: `EnrolledTab` and `TabFragmentViewMixin` are verbatim baseline copies (AST equal, docstrings ignored; AGPL code, same license), `CourseTab` carries every baseline class attribute plus the verbatim `__init__` (nothing else), and the helpers the copied `is_enabled` calls (`has_access`, `CourseEnrollment.is_enrolled`) keep baseline signatures over an in-memory registry. Fake `has_access` supports only `'staff'` (= `user.is_staff` or a course staff role) and raises for other actions.
- Fake test helpers: `reset`, `add_course`, `enroll`, `make_staff`, `set_about_html`, `FakeCourse(id, display_name, other_course_settings)`; overview attributes (`children`, dates, visibility flags, `FakeBlock`) are added by slice 11 when used. `tests/conftest.py` installs the fake into `sys.modules` and resets it around every test.
- Unwrapped platform contracts checked here: `_get_dynamic_tabs` (`tab_type({})`, `tab.is_enabled(course, user=user)`), `course_tab_view` route, `CourseTabView.render_to_fragment` / `handle_exceptions` (bare re-raise of `Http404`), `CourseFields.other_course_settings = Dict(...)`, `DEFAULT_START_DATE` source text (slice 11 compares its package constant), `ProjectType.LMS` == the `plugin_app` URL-config key, `ATOMIC_REQUESTS` parity with `tests/settings.py`.

Slice 5 implementation notes (recorded decisions):
- `tabs.AiAssistantTab` sets `type`, `title` (`gettext_noop`), `priority=45`, `is_dynamic=True`, `is_default=False`, `view_name=None`; `fragment_view_name` is **not** set yet — slice 14 adds it together with `fragments.py` (no dangling import path in between).
- `errors.ERRORS` holds only the codes raised so far (`authentication_required`, `forbidden`, `not_configured`, `misconfigured`); each later slice adds its rows from the section 6 table. `AssistantError(code)` raises `KeyError` for an unknown code.
- `access.assistant_config_for(user, course)`: `user=None` counts as unauthenticated; `ConfigurationError` is chained (`from error`) — it carries only the key name. `access.authorize` (adds `not_found`, course lookup) lands with its first caller in slice 6.
- `tests/test_tab.py` loads the tab class through the `openedx.course_tab` entry point (as the LMS does) and checks the link with a `course_tab_view` reverse stand-in mirroring `lms/urls.py:735-743`; a mutation check (membership removed / configuration ignored) is recorded in `artifacts/tdd/tab-enablement.log`.

Slice 6 implementation notes (recorded decisions):
- `tests/urls.py` (`ROOT_URLCONF`) is `get_plugin_url_patterns("lms.djangoapp")` from the real `edx_django_utils`, so endpoints are reached at the same `/ai_assistant/...` paths the LMS mounts (`lms/urls.py:999`).
- `urls.py` uses `path("courses/<str:course_id>/history/", name="history")` (`str` = `[^/]+`); `views.history` is `@require_GET` (Django's plain 405 for other methods). History stays atomic under `ATOMIC_REQUESTS`; `non_atomic_requests` lands with `ask` (slice 7).
- `access.authorize` returns frozen `CourseAccess(course_key, course, config)`; unparsable keys (`InvalidKeyError`) -> `not_found` before the authentication check; `lms.get_course(key)` (depth 0) `None` -> `not_found`. `errors.ERRORS` gains `not_found`.
- `conversations.history` reads the newest 50 `Message` rows by id and returns them oldest first as `ChatMessage`; a user with no conversation gets `[]` (no row is created by a read).
- Models and `migrations/0001_initial.py` (generated by `makemigrations` in the test container) land here; the `makemigrations --check --dry-run` test (`tests/test_migrations.py`) moves from slice 7 to this slice because the migration ships now.
- `fake_lms.FakeCourse` gains `course_visibility` (baseline `CourseFields.course_visibility`, default `"private"`) so tests can state the public-course case; the plugin never reads it.

Slice 7 implementation notes (recorded decisions):
- `conversations.ask(user, course_key, config, question)` returns the stored `(question, answer)` `ChatMessage` pair (the view needs the stripped question it stored; no duplicate normalisation in the view). The question is stored stripped.
- Slice 7 payload = system `context_text` + **all** stored messages + question; storage appends the user+assistant pair in one `transaction.atomic()` without trimming. Slice 10 adds the 20-message payload bound, the 50-message trim and 16000-char truncation; slice 11 the overview; slice 12 `non_atomic_requests`, `select_for_update` + `reset_count` epoch check (`conversation_reset`).
- `providers.reply` currently builds `OpenAI(api_key=config.api_key, base_url=config.base_url)` and calls `chat.completions.create(model=..., messages=...)`; returns stripped content. Slice 8 adds `EMPTY` key, `timeout=30.0`, `max_retries=0`, `max_tokens`, moderation; slice 9 the error mapping.
- `views.ask` is `@require_POST`; authorization runs before the body is read (non-members get 401/403 even for malformed bodies). Body must be a JSON object with a string `question`; anything else (invalid JSON/UTF-8, non-object, missing/non-string) -> `invalid_request` (400). `errors.ERRORS` gains `invalid_request`, `question_blank`, `question_too_long`.
- `tests/fake_gateway.FakeGateway`: records every request; answers `POST .../chat/completions` from a queue, anything else 404 (slice 8 adds `/moderations`). `tests/conftest.py` `gateway` fixture monkeypatches `providers.OpenAI` with `functools.partial(openai.OpenAI, http_client=<httpx.Client over MockTransport>)`.
- CSRF: `Client(enforce_csrf_checks=True)` without a token -> 403 and nothing stored; with `csrftoken` cookie + `X-CSRFToken` header -> 200.

Slice 8 implementation notes (recorded decisions):
- `providers.reply` builds `OpenAI(api_key=config.api_key or "EMPTY", base_url=config.base_url, timeout=30.0, max_retries=0)`, calls `moderations.create(input=<last message content>)` (no `model`, like the reference), then `chat.completions.create(model, messages, max_tokens=config.max_tokens, temperature=0.5)`. The installed `openai` 2.x refuses an empty `api_key` ("Missing credentials"), so the `EMPTY` sentinel is required, not cosmetic.
- The moderation result is not yet acted on: `flagged` -> `content_flagged`, the 403/404/405/501 fail-open and all error mapping land in slice 9 (test-first there).
- Timeout is observed per request via httpx `request.extensions["timeout"]` (`{"connect","read","write","pool"}` all 30.0), recorded as `RecordedRequest.timeout`; no-retry is observed as exactly one completion request after a 500 (the SDK default would retry and succeed on the fallback answer).
- `tests/fake_gateway.FakeGateway` answers `POST .../moderations` (never flagged) and takes `queue_completion_status(status)` for HTTP error replies alongside `queue_answer(content)`.

Slice 9 implementation notes (recorded decisions):
- `providers.reply` maps every gateway outcome to an `AssistantError` raised `from None` (SDK messages embed the URL and the gateway body): moderation `APIStatusError` with status in `MODERATION_DISABLED_STATUSES = {403, 404, 405, 501}` -> fail open (completion proceeds); `results[0].flagged is True` -> `content_flagged`; missing/empty `results` or non-bool `flagged` -> `provider_bad_response`. For both calls: `APITimeoutError` -> `provider_timeout`, other `APIConnectionError` -> `provider_unreachable`, status 401 -> `provider_auth`, 429 -> `provider_rate_limited`, other statuses (incl. completion 403/404: no fail open there) -> `provider_error`, `APIResponseValidationError`/`ValueError` (invalid JSON body) -> `provider_bad_response`, any other exception -> `provider_error` (catch-all at the external boundary so every failure is a stable learner error). Completion without a non-blank string `choices[0].message.content` (incl. a non-JSON body the SDK returns as `str`) -> `provider_bad_response`.
- The failure log line is emitted by `conversations.ask` (it knows the course key; `providers.reply` keeps its signature): `log.warning("openedx_ai_assistant provider failure code=%s course=%s")`, no `exc_info`; `content_flagged` is logged the same way.
- httpx logs `HTTP Request: POST <gateway URL> ...` at INFO, the LMS root logger level (`openedx/core/lib/logsettings.py:251-254`). `providers.py` adds a filter to the `httpx` logger that drops records only while a `providers` gateway call is in progress (a `contextvars` flag, so other threads/callers keep their httpx logs). DEBUG-level SDK/httpcore logging (which names URLs and payloads) stays operator-controlled; README (slice 18) notes it. Tests capture all loggers at INFO.
- `errors.ERRORS` gains `content_flagged` and the six `provider_*` rows of section 6. Tests: `tests/test_http_provider_failures.py` (39 cases, over the ask/history endpoints); `tests/fake_gateway.FakeGateway` gains `queue_moderation(flagged|status|httpx.Response|exception)` and `queue_completion_reply(httpx.Response|exception)`; its error bodies echo the request URL plus `ERROR_DETAIL` to prove neither leaks.

Slice 10 implementation notes (recorded decisions):
- `conversations.history` now returns **every** stored row oldest first (supersedes the slice-6 read cap of 50): the trim in `ask` is the single 50-message bound, so the stored bound is observable over the history endpoint instead of by inspecting the model.
- `ask` trims inside the append `transaction.atomic()`: it reads the id of the 50th-newest message and deletes the conversation's rows with a smaller id (no sliced `IN (... LIMIT)` subquery, which MySQL rejects). Slice 12 puts this under the `select_for_update` row lock.
- Payload = system `context_text` + the newest `PAYLOAD_HISTORY_LIMIT = 20` stored rows (oldest first) + the question; extra JSON fields of the ask body (e.g. `history`, `messages`, `role`) are ignored, never forwarded (tested).
- The assistant answer is cut to `answer[:STORED_MESSAGE_MAX_LENGTH]` (16000) after `providers.reply` strips it and before storage; the ask response returns the stored (truncated) text, and later payloads carry the truncated text.
- Tests: `tests/test_http_history_bounds.py` (10 cases) set `include_course_overview: false` so the system message is exactly `context_text` independent of slice 11.

Slice 11 implementation notes (recorded decisions):
- `course_overview.course_overview(course_key)` reads `lms.get_course(course_key, depth=2)` and `lms.get_about_html` (`short_description`, `instructor`). Text = heading `Course: <name> (<org> <course>, run <run>)` (+ ` (self-paced)`), `Dates: Start/End/Enrollment start/Enrollment end` (only `datetime` values, `DEFAULT_START_DATE` omitted, `%d %b %Y`), `Description:` / `Instructors:` lines, `Course structure:` with `- <chapter>: <sub>; <sub>` lines; empty parts are left out; joined text cut to 2500. Reference caps kept: course name 200, block names 120, about items 500, 30 chapters, 12 subsections (counted after skipping hidden ones).
- Public data only: chapters/subsections with `visible_to_staff_only` or `hide_from_toc` are skipped with their children; units are never read. Review round 1 (S3) also skips blocks not yet released (`start` > now) and blocks with a nonempty `group_access` (content group/cohort restricted), because the overview is cached per course, not per user.
- HTML in names and about items -> plain text with stdlib `html.parser` (tags become spaces, `script`/`style` content dropped, whitespace squashed, space before punctuation removed). No `nh3` here: the output is prompt text, not HTML.
- Any exception while collecting -> `""` (one guard for the whole overview, unlike the reference's per-part guards; a `log.warning` names only the course) -> system message is `context_text` alone. The Django cache is used unguarded (LMS cache backends are relied on elsewhere the same way): key `openedx_ai_assistant:course-overview:<course_key>`, 3600 s, empty result 60 s.
- `conversations._system_prompt` = `context_text` + `"\n\nGeneral information about this course:\n"` + overview when `include_course_overview` and the overview is non-empty.
- Tests: `tests/test_course_overview_context.py` (14 cases over the ask endpoint, system message read from the fake gateway); `tests/test_http_ask.py` sets `include_course_overview: false` (its exact-payload test predates the overview); `tests/conftest.py` clears the Django cache around every test. `fake_lms` gains `FakeBlock` and the `FakeCourse` date/pacing/children fields (start defaults to the sentinel, as `CourseFields.start`); `tests/test_lms_signatures.py` checks those field names against baseline `CourseFields` / `InheritanceMixin` (`xmodule/modulestore/inheritance.py` added to the stage-1 export) and the package/fake `DEFAULT_START_DATE` against the baseline value.

Slice 12 implementation notes (recorded decisions):
- `views.ask` is `@transaction.non_atomic_requests` (outermost decorator, so Django's `ATOMIC_REQUESTS` wrapper sees it); `conversations.ask` snapshots `epoch = reset_count` **before** reading the payload messages, calls the gateway with no open transaction, then in one `transaction.atomic()` re-reads the row with `select_for_update`, raises `conversation_reset` (409, nothing stored) if the epoch changed, else appends the pair and trims (slice-10 trim now runs under the row lock).
- `conversations.reset(user, course_key)`: `transaction.atomic()` + `select_for_update` on the requesting user's row, delete its messages, `reset_count += 1`; no row -> nothing happens (a reset never creates a conversation). `views.reset` is `@require_POST`, authorizes first (same `access.authorize` rule and codes as history/ask), returns `{"messages": []}`; it stays under `ATOMIC_REQUESTS` (no gateway call). User and course come only from the session and the URL course key; request parameters are ignored (tested).
- `errors.ERRORS` gains `conversation_reset`.
- Concurrency is tested deterministically in one thread: `tests/fake_gateway.FakeGateway` completion queue entries may be a callable run while the gateway call is in flight (it issues the competing reset/ask request through another test client). Those tests use `django_db(transaction=True)` so every request commits as in the LMS; one records `connection.in_atomic_block` during the gateway call. SQLite ignores `select_for_update`; row-lock behaviour on MySQL is a manual real-LMS check.
- Tests: `tests/test_http_reset_isolation.py` (27 cases: reset, reset authorization/CSRF, learner and course isolation incl. course-B settings, reset during in-flight ask -> 409 + empty history, interleaved asks both persisted, gateway outside transactions).

Slice 13 implementation notes (recorded decisions):
- `rendering.render_markdown(text)` = `markdown.markdown(text, extensions=["fenced_code", "tables"])` (GFM-like parity with the reference's `marked` defaults: fenced code, tables; no `nl2br`, as `marked` `breaks: false`) -> `nh3.clean` with `ALLOWED_TAGS` (`a b blockquote br code del em h1-h6 hr i li ol p pre strong table tbody td th thead tr ul`), `ALLOWED_ATTRIBUTES` (`a`: `href`, `title`; `ol`: `start`; `td`/`th`: `align`), `url_schemes={http, https, mailto}` (nh3 keeps relative URLs), `link_rel="noopener noreferrer nofollow"`. nh3 drops `script`/`style` with their content; other disallowed tags are unwrapped (text kept, escaped). No Django/LMS import (plan D1; tested in a subprocess).
- **No `img`** (narrower than the reference's DOMPurify defaults): a model-chosen image URL is fetched without a click and could carry conversation text to a third party (prompt-injection exfiltration). Markdown images therefore render as nothing. No `class`, `style`, `target` or `on*` attributes.
- `views._message_json` adds `html` only for `role == "assistant"` (history and ask `answer`); user messages stay `{"role", "content"}` and are rendered as text by the JS. `content` stays the raw stored model text; HTML is rendered per response, not stored (no migration, renderer changes apply to old messages).
- Tests: `tests/test_markdown_rendering.py` (40 cases over the ask/history endpoints: exact HTML for paragraph/escaping/heading/list/code/fence/quote/table/link; 22 malicious payloads checked structurally with `html.parser`; user messages without `html`). Older endpoint tests: explicit `html` added in `test_http_ask.py`/`test_http_provider_failures.py`; `test_http_history_bounds.py`/`test_http_reset_isolation.py` compare `role`/`content` only (their subject is stored text).

Slice 14 implementation notes (recorded decisions):
- `tabs.AiAssistantTab.fragment_view_name = "openedx_ai_assistant.fragments.AiAssistantFragmentView"`. `fragments.AiAssistantFragmentView(web_fragments.views.FragmentView).render_to_fragment(request, course_id=None, **kwargs)` runs `access.authorize(request.user, course_id)`; any `AssistantError` -> `Http404` with a fixed message (no code, setting or URL). The context holds only the course display name (auto-escaped), the three `reverse("openedx_ai_assistant:<history|ask|reset>")` URLs and `include_course_overview` (review round 1 removed `QUESTION_MAX_LENGTH`); no other configuration value reaches the template.
- Template `openedx_ai_assistant/assistant.html` (Django template, `{% trans %}`, rendered with `render_to_string(..., request=request)` so `{{ csrf_token }}` comes from Django's built-in CSRF context processor; `CourseTabView` is `ensure_csrf_cookie`). DOM contract for slices 15/16 (one assistant per page, fixed ids): root `section.openedx-ai-assistant` with `data-history-url`, `data-ask-url`, `data-reset-url`, `data-csrf-token` (review round 1 removed `data-max-question-length`, unused by the JS); `h2` "AI Assistant" + course name; disclaimer (course-information sentence only when `include_course_overview`, never mentions the current page); `button.openedx-ai-assistant__new` "New conversation" (rendered `disabled`, as in the reference, until JS finds a history); hidden `div.openedx-ai-assistant__confirm` with `__confirm-reset` "Start new conversation" / `__cancel-reset` "Cancel"; transcript `div.openedx-ai-assistant__messages` (`role=log`, `aria-live=polite`, `aria-label=Conversation`; the empty state is drawn by JS); `form.openedx-ai-assistant__form` with `label[for=openedx-ai-assistant-question]` "Your question", `textarea#openedx-ai-assistant-question` (no `maxlength`: review round 1 S1, the browser would truncate; `required`, hint via `aria-describedby`), submit `button.openedx-ai-assistant__send` "Send"; `p.openedx-ai-assistant__status` (`role=status`) and `p.openedx-ai-assistant__error` (`role=alert`). No inline script or `on*` attributes.
- CSS/JS are added with `fragment.add_css_url` / `add_javascript_url(staticfiles_storage.url("openedx_ai_assistant/assistant.css|js"))` (head / foot of `courseware/tab-view.html`). Both files ship now as comment-only files; their behaviour is slices 15/16. Wheel/sdist package data for templates/static stays with slice 17 (test-first there; the editable test install reads the source tree).
- `tests/settings.py` gains `TEMPLATES` (DjangoTemplates, `APP_DIRS=True`, standing in for the LMS `MakoAppDirectoriesLoader`), `django.contrib.staticfiles` and `STATIC_URL="/static/"`.
- Tests: `tests/test_tab_fragment.py` (28 cases, through the entry-point tab's `render_to_fragment(request, course)`): data attributes/URLs, CSRF token accepted by a real `reset` POST with the page's cookie, static URLs resolvable by the staticfiles finders, escaping of the course name, labels/buttons/live regions, disclaimer variants, no key/base_url/model/context/max_tokens/settings JSON in head+body+foot, `Http404` for anonymous (public course), unenrolled (private/public), other-course member, incomplete/malformed settings (learner and staff), course missing from the modulestore.

Slice 15 implementation notes (recorded decisions):
- `scripts/test.sh` stage 4 runs `pytest tests/dom --browser chromium` in `mcr.microsoft.com/playwright/python:v1.58.0-noble` (digest pinned in the script; the image has no `ensurepip`, so the venv is `--system-site-packages --without-pip` and borrows the system pip). New `dom` extra: `playwright==1.58.0` (matches the image browsers), `pytest-playwright==0.7.2`. Stage 2 runs with `--ignore=tests/dom`; both stages always run and the script exits non-zero if either fails. Logs: `artifacts/test/dom.log`, `dom-junit.xml`.
- DOM harness (`tests/dom/conftest.py`): the page is the real fragment (entry-point tab, fake LMS, Django test settings) in a `tab-view.html`-like document; Playwright `page.route` on `http://lms.test/**` serves the page, the real static files (Django staticfiles finders) and mocked history/ask endpoints (`LmsHttp`: queued replies, `"abort"`, `"hold"` + `release_ask`). Assistant `html` comes from the real `render_markdown`; error bodies from the real `errors` table. Every test fails on an uncaught page error. `DJANGO_ALLOW_ASYNC_UNSAFE=true` is set in that conftest only (Playwright's sync API runs an asyncio loop in the test thread).
- `assistant.js`: ES5 + `fetch` in an IIFE (no globals, no AMD, no jQuery); self-initialises on `.openedx-ai-assistant[data-history-url]`. History GET on load (empty state "No messages yet. Ask your first question below."); one request at a time (history or ask): Send disabled while busy or when the question is blank, Enter ignored while busy, `aria-busy` on the transcript, status "Thinking…" plus an `aria-hidden` loading bubble. Ask POSTs `{"question"}` with `X-CSRFToken` from `data-csrf-token`, `credentials: same-origin`; fetch timeout 75 s (plan section 7.2) -> "The request timed out and was cancelled. Please try again." Error text = the server's learner-safe `error.message` when the body has one, else "Error sending question to server. Please try again." (history: "Could not load the conversation history. Please reload the page."); blank question -> "Please enter a question." with no request. Enter sends, Shift+Enter / IME composition inserts a newline. User text via `textContent` (CSS `pre-wrap`), assistant via the server `html` only.
- **Failure recovery differs from the reference on purpose:** the reference keeps the unsent question bubble; here the bubble is removed (the server stored nothing, and the transcript mirrors server history, as a reload would show), the question goes back into the textarea, and the empty state returns if the transcript is empty.
- Reset/New conversation behaviour is untouched (button stays as rendered, `disabled`); it lands in slice 16 with the legacy RequireJS smoke, height/scroll checks and screenshot. `assistant.css` already bounds the transcript (`max-height: 60vh`, scrolls); slice 16 tests it.
- Tests: `tests/dom/test_chat_ui.py` (20 cases incl. 7 failure variants and a 75 s timeout via `page.clock`); mutation checks (user text as HTML, no busy guard, question not restored, Shift+Enter sends) recorded in `artifacts/tdd/browser-chat-ui.log`.

Slice 16 implementation notes (recorded decisions):
- Reset UI (reference `chatgptxblock.js` "New conversation" ported): `New conversation` is enabled only when the transcript holds user/assistant messages and no request is in flight (history, ask and reset share the one-request-at-a-time `busy` flag). Clicking it hides the button and shows the confirm bar, focus moves to **Cancel** (safe default; the reference does not move focus, but the hidden button would otherwise drop keyboard focus). Cancel hides the bar, restores the button and its focus; nothing is sent. Confirm POSTs `data-reset-url` with `X-CSRFToken` (no body), status "Starting a new conversation…", confirm button disabled; success -> bar closed, transcript cleared to the empty state, focus on the question; failure -> learner-safe server `error.message` or "Could not start a new conversation. Please try again.", transcript and confirm bar kept, focus back on the confirm button. Asking closes an open confirm bar (reference behaviour). The reset uses the same 75 s fetch timeout.
- Reload behaviour is the history endpoint's: DOM tests set the mocked history to what the server stores after an ask / reset and reload (server persistence itself is covered by slices 7 and 12).
- Sanitization in the browser: 17 hostile Markdown/HTML answers (script, event handlers, `javascript:`/mixed-case/`data:` links, svg/iframe/object/embed/form/style/link/base, mXSS, tracking image) rendered by the real `render_markdown`, via history and via ask; assertions: no forbidden elements, no `on*`/`style`/`target`/`src`/`srcdoc`/`action` attributes, every `href` http/https/mailto with `rel="noopener noreferrer nofollow"`, links clicked/hovered, `window.__xss` unset, no request to any host but the mocked LMS. Course name markup is shown as text.
- Legacy smoke: RequireJS 2.3.7 (`package.json:87`) from `https://registry.npmjs.org/requirejs/-/requirejs-2.3.7.tgz`, sha256 `31f3330c…737d` pinned in `tests/dom/test_legacy_requirejs.py` (matches the registry sha512 integrity), cached in `.cache/requirejs/`; baseline `common/static/js/RequireJS-namespace-undefine.js` added to the stage-1 export and `/baseline` now mounted read-only into the DOM stage. Two variants (RequireJS globals kept; LMS `base_vendor_js` order with the namespace shim); the page calls `require([...])` after the plugin (an anonymous `define` would fail there). Asserts: no console errors, no page errors, ask works, the loader's `define` still a function, no new `window` globals.
- Layout: transcript `<= 60vh` (bounded box, scrolls, opens at the newest message; page height grows by at most that bound), a new answer scrolls into view, 360 px viewport has no horizontal page overflow and long words wrap inside bubbles. Screenshot `artifacts/ai-assistant.png` (1024x900, full page) is written by `tests/dom/test_layout.py` on every run and committed.
- These sanitization/legacy/layout tests passed at red (behaviour shipped with slices 13/15); mutation checks (raw `content` as HTML, UMD tail, `max-height` removed, `overflow-wrap` removed) are recorded in `artifacts/tdd/browser-reset-sanitize-legacy.log`.

Slice 17 implementation notes (recorded decisions):
- `scripts/test.sh` `run_dist_suite` (stage 3) runs between the Python and DOM stages. It exports the checkout's tracked + untracked non-ignored files (`git ls-files --cached --others --exclude-standard`, host git only) to a temp dir, so no stale `*.egg-info`/`SOURCES.txt`, caches or `.baseline` reach the build, and runs `python -m build` (sdist, then the wheel built from that sdist; `build` unpinned, versions printed to `artifacts/test/dist.log`) into `dist/` (gitignored, recreated each run).
- Each artifact is installed (`pip install <artifact> pytest`, nothing else) into its own fresh `python:3.11-slim` container (same digest as stage 2), workdir `/tmp`. Mounts: `dist/` (ro), `tests/install/` (ro), `tests/test_configuration.py` (ro, the existing configuration tests run unchanged against the installed package), `.cache/pip` and `artifacts/test/` (output: `dist-wheel-junit.xml`, `dist-sdist-junit.xml`). Deviation from section 9's wording "mounts only dist/ and tests/install/": the single configuration test file is mounted too instead of being duplicated; the source package and chatgpt-xblock are never mounted. Stage 2 now passes `--ignore=tests/install`.
- `tests/install/test_installed_distribution.py` (32 cases; `ASSISTANT_DIST_ARTIFACT` names the artifact): `import chatgptxblock` -> `ModuleNotFoundError`; no installed distribution named like chatgpt-xblock; the package is imported from site-packages; LMS-free modules (`configuration`, `errors`, `providers`, `rendering`, `apps`, `models`, `migrations`, with minimal `settings.configure`) import; every other module fails only on a missing edx-platform root (`lms`, `xmodule`, `common`, `openedx`, `cms`); entry points via `importlib.metadata` (`openedx.course_tab` value + AST check that the installed `tabs.py` defines `AiAssistantTab`, since loading it needs the LMS; `lms.djangoapp` loads the AppConfig with its `plugin_app` URL config); template/static/migrations recorded in `RECORD` and present on disk and in the archive; the sdist also ships README, LICENSE, MANIFEST.in, pyproject, `scripts/test.sh` and `tests/` (the wheel ships no tests); no caches/local state in archives; forbidden-dependency scan = no chatgpt-xblock `Requires-Dist` (installed metadata and archive METADATA/PKG-INFO), AST scan of every `.py` in the archive for `import`/`from`/literal `import_module`/`__import__` of `chatgptxblock`, no `ai_endpoint.py` and no definition of the reference module's public functions (`get_course_ai_settings`, `get_course_block`, `resolve_endpoint`).
- `MANIFEST.in`: README/LICENSE/MANIFEST.in/pyproject, `templates/*.html`, `static/*.js *.css`, `graft tests`, `scripts/test.sh`, `global-exclude __pycache__ *.py[cod]`. Package data reaches the wheel through setuptools' default `include-package-data` for `pyproject.toml` projects; no `[tool.setuptools.package-data]` added (one source of truth).

Slice 18 implementation notes (recorded decisions):
- `README.md` replaces the benchmark placeholder with operator documentation. `tests/test_readme.py` (15 cases, stage 2) finds README sections by heading, so the headings are part of the contract: "Compatibility and dependencies", "Installation", "Course configuration (Advanced Settings)" (+ "Settings reference", "Fixing configuration errors"), "When the tab appears", "Limits", "Logging", "Rollback", "Manual verification in a real LMS", "Development and tests". A "Behaviour and data" section (moderation, failures, rendering, storage, concurrency strategy, accessibility) is documented but not asserted.
- The copyable JSON is the SPEC §3 example except `api_key`, which is the obvious placeholder `replace-with-the-course-gateway-key` (§10: docs never present secrets as real values). The test parses it with `parse_assistant_settings` and compares with independent expected values; the `openai` specifier in the upgrade command is checked against `pyproject.toml`.
- No-XBlock checks: every `pip install`/`INSTALLED_APPS` line is free of `chatgpt`/`xblock` (the test requires at least one such line, so it cannot pass vacuously); the README never uses "shares"/"shared state".

Acceptance for every slice: its new tests fail first for the stated reason, then pass; full `scripts/test.sh` stages added so far are green; no edits outside this repo.

## 11. Non-goals

Generic provider framework; extra settings backend (SiteConfiguration/Django settings/env); rate-limiting subsystem (infra-level limiting is documented follow-up); MFE fork or MFE menu entry; XBlock changes or reuse; streaming responses; translations; analytics/retention jobs; user-retirement pipeline integration (rows cascade on user deletion; retirement keeps the user row, so `USER_RETIRE_LMS_MISC` integration is follow-up, documented with a manual deletion step in README "Known limitations"); testing against a real LMS.

## 12. Install / migrate / deploy / rollback

1. Install into the LMS (and CMS) Python env: `pip install openedx-ai-assistant==<ver>` then `pip install -U "openai>=1,<3"` (documented conflict with base.txt `openai==0.28.1`).
2. No settings edits: `lms.djangoapp` entry point adds the app and URLs; `openedx.course_tab` adds the tab.
3. `./manage.py lms migrate openedx_ai_assistant` (creates two tables).
4. `./manage.py lms collectstatic` (plugin JS/CSS), restart LMS (and CMS so tab type is known).
5. Studio: enable `FEATURES['ENABLE_OTHER_COURSE_SETTINGS']` if needed; add the `ai_assistant` section to Advanced Settings -> "Other Course Settings".
6. Manual real-LMS check: enrolled learner sees "AI Assistant" at priority 45; unenrolled/anonymous do not; ask/reset work.
Rollback: remove the course setting (tab disappears immediately), or `./manage.py lms migrate openedx_ai_assistant zero` (drops conversation data — one-way for data) then `pip uninstall openedx-ai-assistant`, restore `openai` pin if the XBlock does not need 1.x, restart. No MFE rebuild either way.

# IMPLEMENTATION_PLAN — `openedx-ai-assistant`

Status: Architecture & plan (PROMPT.md step 2). No feature code yet.
Baseline: `EDX_PLATFORM_SHA=83d5f8ad8406100c592860326a9b41d0d1ab5933` (branch `open-release/ulmo-sms.master`).
This plan is the build contract for the TDD implementation subagents. Update it when implementation changes the approach.

---

## 1. Repo / package boundary

```text
Remote:            https://github.com/epfl-cede/openedx-ai-assistant
Checkout:          ~/src/openedx-ai-assistant     (implementation target, WRITABLE)
Platform source:   ~/src/edx-platform             (READ-ONLY; baseline EDX_PLATFORM_SHA)
XBlock reference:  ~/src/chatgpt-xblock           (READ-ONLY; behavioral reference only)
Distribution name: openedx-ai-assistant
Python package:    openedx_ai_assistant
```

- One new, self-contained Python package `openedx_ai_assistant/` in this repo, plus `tests/`, `scripts/`, packaging metadata, and docs. Everything lives in this repo only.
- `edx-platform` and `chatgpt-xblock` are read-only references. They are never modified, committed, branched, cleaned, or reset.
- **No XBlock dependency / import / vendor.** The plugin never declares `chatgpt-xblock`/`chatgptxblock` in install/test/dev/optional dependency metadata, never imports it, never vendors it, and never copies `ai_endpoint.py`. Relevant reference behavior is *ported* into this package's own modules with SPEC section 3/4 values winning over reference constants.
- `chatgpt-xblock` may coexist at runtime; coexistence is optional and neither package shares module state.

Compatibility pins (verified at `EDX_PLATFORM_SHA`, `requirements/edx/base.txt`):

| package | pin | use in this plugin |
|---|---|---|
| Django | `django==5.2.11` | LMS app, views, models |
| openai | `openai==0.28.1` (base) | plugin declares `openai>=1,<3` (documented conflict) |
| edx-django-utils | `edx-django-utils==8.0.1` | `PluginURLs` / `PluginSettings` |
| opaque-keys | `edx-opaque-keys[django]==3.0.0` | `CourseKey`, `CourseKeyField` |
| web-fragments | `web-fragments==3.1.0` | `Fragment` |

---

## 2. Modules, interfaces, adapters, seams

### 2.1 Module map (SPEC section 6 structure, plus one justified addition)

```text
openedx_ai_assistant/
  __init__.py
  apps.py           # Django AppConfig + lms.djangoapp PluginURLs registration (no edx-platform imports)
  tabs.py           # openedx.course_tab entry-point class AIAssistantTab
  fragments.py      # EdxFragmentView subclass -> full-page Fragment (page authorization + config + template)
  urls.py           # package-owned chat/history/reset routes (course-scoped)
  views.py          # thin JSON views: ask / history / reset (authorization + HTTP validation only)
  access.py         # [ADDED] single authorization rule: authenticated + enrolled-or-staff + course match
  conversations.py  # application interface: chat(user, course_key, question) / history / reset
  configuration.py  # course Advanced Settings resolution + validation (pure validator + resolve-by-course-key)
  providers.py      # OpenAI SDK adapter + moderation + stable error mapping
  lms.py            # ONLY module that imports edx-platform modules (thin adapters)
  models.py         # ConversationMessage + Conversation (per user/course persistence)
  migrations/
  templates/openedx_ai_assistant/
  static/openedx_ai_assistant/ (css/ js/ vendor/)
```

**Recorded decision — `access.py`:** the suggested structure had no authorization module, but the rule "authenticated AND (enrolled OR staff) AND course match" is used by the fragment page plus three JSON endpoints. A single tiny `access.py` keeps one spelling of that rule and is imported by both `fragments.py` and `views.py` (better locality than duplicating it in two modules). It contains only package logic over the `lms.py` adapters.

### 2.2 Import discipline (testability seam)

- `lms.py` is the **only** module that imports edx-platform modules. No other module imports `lms.*`, `xmodule.*`, `openedx.*`, or `common.djangoapps.*`.
- `apps.py` must not import edx-platform at module import time (the test container has no edx-platform). It imports Django + `edx_django_utils.plugins` only.
- `opaque_keys`, `web_fragments`, `edx_django_utils` are ordinary pip dependencies (present in `base.txt`); they are imported directly where needed (`CourseKey.from_string` in `views.py`/`fragments.py`, `Fragment` in `fragments.py`).
- Django test settings inject **fake edx-platform modules** into `sys.modules` for the paths `lms.py` imports, before `openedx_ai_assistant` is imported. The fakes mirror the real signatures; the signature test (section 7) cross-checks them against the pinned source.

### 2.3 Public interfaces (what edx-platform consumes)

| Interface | Shape | Consumer |
|---|---|---|
| `tabs.AIAssistantTab` | `type='ai_assistant'`, `title='AI Assistant'`, `priority=45`, `is_dynamic=True`, `is_enabled(course, user=None)`, inherits `TabFragmentViewMixin`+`EnrolledTab` | `openedx.course_tab` entry point + `_get_dynamic_tabs` |
| `fragments.AIAssistantFragmentView` | `render_to_fragment(request, course_id=None, **kwargs) -> web_fragments.Fragment` | `TabFragmentViewMixin.fragment_view` via `fragment_view_name` |
| `urls.py` | Django URLconf with `history/`, `ask/`, `reset/` | `PluginURLs` (LMS) |
| `views.*` | Django views returning JSON | the LMS router |
| `conversations.*` | `chat(user, course_key, question, provider=None, configuration=None)`, `history(user, course_key)`, `reset(user, course_key)` | `views.py` only |
| `configuration.*` | `validate_ai_assistant(raw) -> Configuration`, `resolve(course_key) -> Configuration`, error types | `tabs.py` (pure validator), `views.py`/`fragments.py` (resolve) |
| `providers.AssistantProvider` | `moderate(text)`, `complete(messages)`, error mapping | `conversations.py` only |
| `access.authorize(user, course_key) -> raises` and `access.is_enrolled_or_staff(user, course_key) -> bool` | package authz rule | `views.py`, `fragments.py` |

### 2.4 `lms.py` adapter list (each pointer verified at `EDX_PLATFORM_SHA`)

| adapter name in `lms.py` | wraps | edx-platform symbol / file:line |
|---|---|---|
| `EnrolledTab` | tab base class | `lms/djangoapps/courseware/tabs.py:21` (`is_enabled` at `:26`) |
| `TabFragmentViewMixin` | fragment tab mixin | `xmodule/tabs.py:246` (`render_to_fragment` `:287`, generic-tab `link_func` `:257`) |
| `EdxFragmentView` | fragment view base | `openedx/core/djangoapps/plugin_api/views.py:19` |
| `CourseEnrollment` | enrollment helper | `common/djangoapps/student/models/course_enrollment.py` (class; `is_enrolled` at `:898`) |
| `has_access` | staff/access helper | `lms/djangoapps/courseware/access.py:126` |
| `get_course` | LMS course-block fetch | `lms/djangoapps/courseware/courses.py:83` |
| `get_course_with_access` | authorized course fetch | `lms/djangoapps/courseware/courses.py:99` |
| `get_course_overview_with_access` | authorized overview fetch | `lms/djangoapps/courseware/courses.py:139` |
| `CourseKeyField` | model course-key field | `opaque_keys.edx.django.models.CourseKeyField` (see note) |

**Recorded decision — `CourseKeyField`:** `lms.py` re-exports the direct `opaque_keys.edx.django.models.CourseKeyField` (from `edx-opaque-keys[django]==3.0.0`), *not* the deprecated edx-platform wrapper. The wrapper `openedx/core/djangoapps/xmodule_django/models.py:67` only exists for backwards compatibility and emits a bogus `DeprecationWarning` on instantiation. Its edx-platform provenance is `openedx/core/djangoapps/xmodule_django/models.py:67` (the deprecated subclass) and the real platform usage `openedx/core/djangoapps/content/course_overviews/models.py:73` (`CourseOverview.id`, import at `:23`). The signature test verifies (a) every edx-platform-resident symbol above at its recorded `file:line`, and (b) that the deprecated wrapper subclasses the exact field our adapter imports and that `CourseOverview.id` uses it with `db_index=True, primary_key=True, max_length=255`.

`CourseKey.from_string` (URL parsing) is `opaque_keys`, not edx-platform; it is used directly in `views.py`/`fragments.py`.

---

## 3. Settings schema, defaults, validation

Source of truth: course Advanced Settings `other_course_settings["ai_assistant"]`, read only through `configuration.py`. No SiteConfiguration, Django-settings, environment-variable, or public-OpenAI fallback.

| key | type | rule | default |
|---|---|---|---|
| `base_url` | string | **Required**, nonblank after strip; must be `http`/`https` with a host | — (missing/blank = incomplete) |
| `model_name` | string | **Required**, nonblank after strip | — (missing/blank = incomplete) |
| `api_key` | string | Optional; placeholder `your-openai-api-key-here` counts as empty and is never sent | `""` |
| `max_tokens` | integer | Optional; booleans rejected; range `1..4000` | `500` |
| `context_text` | string | Optional; at most 4000 chars after strip | `"You are a helpful teaching assistant. Provide concise, factual answers."` |
| `include_course_overview` | boolean | Optional | `true` |

- Unknown keys are ignored.
- Section missing / not an object / required key missing or blank → **incomplete configuration**: tab not enabled; endpoints return learner-safe `"not configured"` error.
- Wrong type / out-of-range value → **malformed configuration**: tab not enabled; endpoints return learner-safe error; README gives course staff the actionable fix.
- **Never clamp** malformed values silently. Wrong types are not coerced (`"500"` is not `500`; `1` is not `true`; booleans are not integers).

`configuration.py` exposes:
- `validate_ai_assistant(raw: dict|None) -> Configuration` — pure, no LMS I/O; returns a validated value object or raises `IncompleteConfiguration`/`MalformedConfiguration`. Used directly by `tabs.py` (course block already in hand).
- `resolve(course_key) -> Configuration` — calls `lms.get_course(course_key)`, reads `course.other_course_settings["ai_assistant"]`, then `validate_ai_assistant`. Used by `views.py`/`fragments.py`.

`tabs.AIAssistantTab.is_enabled(course, user=None)` = `EnrolledTab`-style access check AND `validate_ai_assistant(course.other_course_settings.get("ai_assistant"))` succeeds (i.e. `base_url` and `model_name` complete).

---

## 4. Conversation schema, limits, concurrency strategy

### 4.1 Persistence schema

- `Conversation` — one head row per `(user, course_key)`; fields `user` (FK `settings.AUTH_USER_MODEL`), `course_key` (`CourseKeyField`), `next_seq` (`PositiveBigIntegerField`, default 1), `updated_at`; `unique_together (user, course_key)`.
- `ConversationMessage` — one row per message; fields `user` (FK, indexed), `course_key` (`CourseKeyField`), `seq` (`PositiveBigIntegerField`), `role` (`choices=(("user","user"),("assistant","assistant"))`), `content` (`TextField`, max 16000 stored), `created` (`auto_now_add`); `unique_together (user, course_key, seq)`; index `(user, course_key, seq)`.

Only bounded user/assistant text is persisted. API keys are **never** persisted. Migration is additive and reversible.

### 4.2 Limits (fixed; each is tested)

- Provider request timeout **30 s**; `max_retries=0`.
- Question: **1..4000** chars after strip; blank/whitespace-only rejected; oversized rejected, never truncated.
- Stored message: **≤16000** chars each; assistant replies over the limit are truncated deterministically before storage.
- Stored history: **last 50** messages per `(user, course_key)`; older dropped.
- Provider payload: `system` prompt, then **last 20** stored history messages, then the new question; only roles `system`/`user`/`assistant`, server-produced content.
- `max_tokens`: from config, `1..4000`, default 500.
- `context_text`: ≤4000 chars.
- Course overview: ≤**2500** chars, **30** chapters, **12** subsections per chapter (reference constants; port, do not import).

### 4.3 Concurrency strategy (chosen)

**Two-phase persist under a commit-only lock (no DB transaction/lock across the provider call).**

1. **Provider phase (no transaction open):** read a consistent bounded snapshot of stored history for prompt context (a plain read; a slightly stale snapshot is acceptable and bounded), run moderation then completion. On any failure → persist **nothing**, return a stable error (question remains repeatable, matching the reference).
2. **Commit phase (short `transaction.atomic()` only after success):** acquire the per-`(user, course)` head row with `select_for_update`; take `seq = head.next_seq`; insert the user message at `seq` and the assistant message at `seq+1`; set `head.next_seq += 2`; commit and release the lock immediately.
3. First-write race on the head row is resolved with `get_or_create` + a single `IntegrityError` retry (unique `(user, course_key)`); after the row exists, `select_for_update` serializes commits on MySQL and the `(user, course_key, seq)` unique index is the invariant that makes a lost update impossible on SQLite too.

No naive read-modify-write: sequence assignment happens only under the commit lock. No lock held during the network call: the provider call is made outside `atomic()`.

**What matters to test:**
- two concurrent `ask` requests (threads + `threading.Barrier` + slow fake provider) both persist **both** messages; `seq` strictly increases; unique constraint holds; no message lost;
- a provider/moderation failure leaves history unchanged;
- the provider fake observes `django.db.connection.in_atomic_block is False` while the provider call is in flight (proves no txn lock is held across the call).

---

## 5. URL and access-control map

| route | method | owner | authn | authorization | CSRF | notes |
|---|---|---|---|---|---|---|
| `/courses/<course_key>/tab/ai_assistant/` | GET | edx-platform `course_tab_view` (`lms/urls.py:741` → `CourseTabView`) | platform `get_course_with_access(user,'load',course_key)` | **our `fragments.AIAssistantFragmentView` re-checks** authenticated + enrolled-or-staff + course match; otherwise `Http404` | page sets CSRF cookie (`ensure_csrf_cookie`); our template exposes `csrftoken` for JS | page renders full LMS shell with our `Fragment` |
| `/courses/<course_key>/ai_assistant/history/` | GET | ours | `access.authorize(user, course_key)` | same | GET (no CSRF needed; still authorized) | returns `{messages: [...]}` server-truth only |
| `/courses/<course_key>/ai_assistant/ask/` | POST | ours | `access.authorize(user, course_key)` | same | Django `CsrfViewMiddleware` (no `@csrf_exempt`) | JSON `{question}` in; `{answer}` / stable error out |
| `/courses/<course_key>/ai_assistant/reset/` | POST | ours | `access.authorize(user, course_key)` | same | Django `CsrfViewMiddleware` | clears server-side history |

- Course key is always taken from the **URL**, parsed with `CourseKey.from_string`; the client never supplies a course key in the body.
- `access.authorize(user, course_key)` = user is authenticated AND (`CourseEnrollment.is_enrolled(user, course_key)` OR `has_access(user, "staff", course, course_key)`). Anonymous/unenrolled/cross-course → `Http404` (JSON: 404). Menu visibility is never trusted as authorization.
- Layering: `views.py` (authz + HTTP JSON validation) → `conversations.py` (application: persistence, limits, prompt, provider orchestration) → `providers.py` (SDK + moderation + error mapping). The provider SDK never appears in views or JavaScript.
- `apps.py` `PluginURLs` uses `REGEX = r'^courses/<course-key-pattern>/ai_assistant/'` where `<course-key-pattern>` is our own literal (see recorded decision below), so `apps.py` stays importable without edx-platform.

**Recorded decision — course-key URL regex:** `apps.py`/`urls.py` define a local `COURSE_KEY_PATTERN = r'(?P<course_key_string>[^/+]+(/|\+)[^/+]+(/|\+)[^/?]+)'` (semantically identical to `openedx.core.constants.COURSE_KEY_PATTERN`) instead of importing `openedx.core.constants`. This keeps the package importable in the edx-platform-free test container. The generic course-tab route itself stays platform-owned and is not re-declared.

---

## 6. Ordered vertical TDD slices

Each slice = ONE observable behavior + ONE failing test + a minimal implementation target. Phases follow SPEC section 8 seams. Slices are cumulative.

| # | phase | observable behavior (failing test) | minimal implementation target |
|---|---|---|---|
| 1 | packaging | distribution metadata declares `openedx.course_tab` entry point `ai_assistant`, `lms.djangoapp` registration, and package data; no `chatgpt-xblock` dependency | `pyproject.toml` + package skeleton + `apps.py`/`tabs.py` stubs; entry-point + metadata test |
| 2 | seam | `lms.py` adapters wrap exactly the symbols in §2.4 and the signature test passes against `EDX_PLATFORM_SHA` | `lms.py` + fake edx modules in test settings + signature-verification test |
| 3 | config | `validate_ai_assistant` implements every §3 key/type/rule/default; missing/blank required → incomplete; wrong type/range → malformed; unknown ignored; no clamping; placeholder key → empty | `configuration.py` pure validator + table-driven test |
| 4 | tab | tab class has `type`/`title`/`priority`/`is_dynamic` and is discovered as the `ai_assistant` course-tab plugin | `tabs.AIAssistantTab` attributes + entry-point discovery test |
| 5 | tab | tab enablement matrix: authenticated enrolled-or-staff with complete config → enabled; anonymous, unenrolled, incomplete, malformed → disabled | `is_enabled` using `EnrolledTab` semantics + `validate_ai_assistant` |
| 6 | persistence | `Conversation`/`ConversationMessage` models + migration exist with course-key field + uniqueness; deterministic migration | `models.py` + `migrations/0001_initial.py` |
| 7 | conversation | `history(user, course_key)` returns an empty bounded list for a new conversation | `conversations.history` |
| 8 | provider | real OpenAI adapter is configured with the right URL/model/empty-key/timeout(30)/`max_retries=0`/`max_tokens`, observable via SDK config (no network) | `providers.py` client construction test |
| 9 | conversation | `chat` happy path with fake provider: moderation runs **before** completion; success persists exactly user+assistant; returns assistant text | `conversations.chat` + moderation→completion ordering |
| 10 | conversation | provider failure persists **no** fabricated assistant message; history unchanged; stable error; question repeatable | `chat` failure path |
| 11 | moderation | flagged input blocked; disabled `/moderations` fails open; auth error from moderation is explicit | moderation behavior |
| 12 | prompt | prompt contains teaching-assistant system text + public course overview; never credentials/settings JSON/instructor-only content; never claims "last unit viewed" | prompt/context construction |
| 13 | limits | question 1..4000 (blank/whitespace/oversized rejected, never truncated); stored message 16000 truncation; history last 50; provider payload last 20 + system + new question; `max_tokens`/`context_text`/overview caps | limit enforcement in `conversations.py` |
| 14 | concurrency | two concurrent asks both persist both messages; unique `seq`; no lost update; provider sees no open txn | commit-phase lock + retry + concurrency test |
| 15 | http | `ask` endpoint: anonymous/unenrolled/cross-course rejected; malformed JSON / blank / oversized rejected; CSRF enforced; success; provider failure | `views.py` + `urls.py` + access checks |
| 16 | http | `history` endpoint: authorization + returns server history; isolation (learner A cannot read learner B) | `history` view + isolation |
| 17 | http | `reset` endpoint: authorization + resets server-side; reload restores a successful conversation | `reset` view |
| 18 | isolation | course A settings/history never used for course B (endpoint level, across later requests) | cross-course isolation tests |
| 19 | page | generic tab page: `AIAssistantFragmentView` rejects anonymous/unenrolled and renders "not configured" for incomplete config (direct URL) | `fragments.py` + template + page authorization |
| 20 | dom | real shipped HTML/JS/CSS renders initial history + empty state; user/assistant bubbles; user text escaped; assistant Markdown sanitized (DOMPurify + marked) | `templates/` + `static/js` + Playwright test |
| 21 | dom | ask success/failure; loading + disabled controls (one request at a time); Enter send / Shift+Enter newline; question restored on recoverable failure | JS interaction + Playwright test |
| 22 | dom | New-conversation reset with confirm + cancel; cancel keeps history; confirm clears | JS reset + Playwright test |
| 23 | dom | legacy smoke: page loads RequireJS before plugin assets → no console errors | legacy smoke page + Playwright test |
| 24 | packaging | wheel + sdist build; install each into fresh `python:3.11-slim` (never saw chatgpt-xblock); `import chatgptxblock` fails; imports + entry-point check pass | build/install script + test |
| 25 | independence | scan shipped + test source for forbidden `chatgptxblock` imports / `ai_endpoint.py` copy / XBlock dependency | scan test |
| 26 | deps | dependency-resolution vs `base.txt` reports only the `openai` conflict | resolver test |
| 27 | security | no API key/URL/exception/settings JSON in HTML/JS/URLs/logs/client responses; learner-safe errors; model output sanitized | security scan + error tests |
| 28 | docs | README covers install, `openai` upgrade note, activation, migration, restart, rollback, copyable settings JSON, tab-appearance rule, no-XBlock/no-MFE notes, manual real-LMS steps | `README.md` + docs test (or checklist assertion) |

---

## 7. Test matrix and environment limitations

### 7.1 Environment (SPEC section 8)

- Only Docker with public images: `python:3.11-slim` (Python suites) and `mcr.microsoft.com/playwright/python` (DOM suite). No `docker build`, no `epflcede/*`, no MongoDB/MySQL, no full edx-platform install.
- Mount checkout at `/workspace`; `pip install` only this project's declared deps + test extras; run from `/workspace`.
- `~/src/edx-platform` may be mounted **read-only for signature checks only**; never on `sys.path` for app imports, never used for test discovery. `~/src/chatgpt-xblock` is **never mounted**.
- Single documented command: `scripts/test.sh` (thin wrapper; `make test` delegates to it). It reproduces the whole suite from a clean checkout.

### 7.2 LMS seam

- Every edx-platform symbol goes through `lms.py` (list in §2.4). Tests replace adapters with source-verified fakes.
- **Signature-verification test** parses baseline source (read-only mount or `git show ${EDX_PLATFORM_SHA}:<path>`) and asserts each wrapped symbol exists with the parameters the adapter calls. Fakes that drift fail CI.
- Lightweight Django settings: SQLite (`:memory:` or temp file), `INSTALLED_APPS = ['openedx_ai_assistant']`, adapters faked.
- Real LMS is **not** run; documented in README + `TEST_RESULTS.md` as a manual post-deploy check.

### 7.3 Coverage of the SPEC section 9 matrix

The slices in §6 cover, end to end: tab enablement (4,5), authorization (5,15,16,17,19), config validation (3), ask/history/reset HTTP (15,16,17), persistence/isolation (6,7,9,16,18), provider/moderation behavior (8,9,10,11), limits (13), prompt/course-context (12), DOM/UI (20,21,22,23), packaging/independence (1,24,25), signature check (2), dependency resolution (26), secrets/error safety (27).

### 7.4 Not run

- Real LMS integration, real modulestore, real enrollment/staff checks, real provider network, real gateway moderation: all out of scope (manual post-deploy check only). Never claimed as run.

---

## 8. Non-goals and delivery/ops sequence

### 8.1 Explicit non-goals (SPEC section 6 "out of scope")

- A speculative generic provider framework (only the single OpenAI gateway adapter, hardcoded mapping).
- An extra settings backend (only `other_course_settings["ai_assistant"]`).
- A large rate-limiting subsystem (infrastructure-level rate limiting is documented as follow-up work only).
- An MFE fork; an unrelated design system; a copied XBlock package.
- Editing edx-platform URLs / `frontend-app-learning` / any MFE.
- Moving the tab into chatgpt-xblock; any XBlock unit, runtime, or usage-id.
- Real-LMS or real-network test execution.

### 8.2 Install / migrate / deploy / rollback sequence (README topics)

1. `pip install openedx-ai-assistant` (wheel/sdist built in this repo).
2. `pip install -U "openai>=1,<3"` (documented conflict with base `openai==0.28.1`; the production image already upgrades openai for the XBlock).
3. Ensure `lms.djangoapp` and `openedx.course_tab` entry points are active (automatic with the distribution).
4. `./manage.py lms migrate openedx_ai_assistant` (additive: `Conversation` + `ConversationMessage`).
5. Restart LMS.
6. Configure a course: Advanced Settings → `other_course_settings` → copyable `ai_assistant` JSON (§3). Tab appears when the user is authenticated enrolled-or-staff and `base_url`+`model_name` are complete.
7. Rollback: `./manage.py lms migrate openedx_ai_assistant zero` (reversible, additive-only) then downgrade/uninstall the distribution; no MFE rebuild needed; chatgpt-xblock is unaffected and not required.

---

## Closing decisions record (SPEC section 7)

1. `access.py` added (one spelling of the authz rule). 2. `lms.py` re-exports the direct `opaque_keys.edx.django.models.CourseKeyField`, not the deprecated wrapper. 3. Local `COURSE_KEY_PATTERN` literal in `apps.py`/`urls.py` so the package imports without edx-platform. 4. Concurrency = two-phase persist under a commit-only `select_for_update` lock + `(user, course_key, seq)` unique invariant + single `IntegrityError` retry. 5. SPEC §3/§4 values override reference constants (30 s timeout, 20-message payload, 50-message store, course-level `model_name`/`max_tokens`/`context_text`/`include_course_overview`).

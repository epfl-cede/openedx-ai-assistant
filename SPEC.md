# SPEC: standalone `openedx-ai-assistant` course-tab plugin

This is the approved product contract. `PROMPT.md` covers orchestration, workspace, review, and delivery protocol. Section numbers here are what reviewers cite.

## 1. Boundaries

```text
Remote:            https://github.com/epfl-cede/openedx-ai-assistant
Checkout:          ~/src/openedx-ai-assistant     (implementation target)
Platform source:   ~/src/edx-platform             (read-only)
XBlock reference:  ~/src/chatgpt-xblock           (read-only)
Distribution:      openedx-ai-assistant
Python package:    openedx_ai_assistant
Purpose:           Open edX native AI Assistant course tab + LMS chat endpoints
XBlock coupling:   none; installable and testable without chatgpt-xblock
```

Platform compatibility baseline: `~/src/edx-platform` as checked out on branch `open-release/ulmo-sms.master`, pinned to its HEAD at run start (`EDX_PLATFORM_SHA`; Python 3.11, Django 5.2.x). Read baseline files directly from that checkout. If HEAD moves during the run, keep using `git -C ~/src/edx-platform show ${EDX_PLATFORM_SHA}:<path>`. Never check out, fetch, branch, or modify that repository. Take the exact Django and `openai` pins from `requirements/edx/base.txt` at `EDX_PLATFORM_SHA` and record them; do not assume them.

`~/src/chatgpt-xblock` is a behavioral reference only for:

- course endpoint resolution and validation semantics (`chatgptxblock/ai_endpoint.py`);
- UI, moderation, provider-error handling, conversation behavior, and the course-overview behavior to match where appropriate.

Hard boundaries:

- Do not modify, commit to, branch, clean, or reset `chatgpt-xblock` or `edx-platform`.
- Do not move the AI Assistant tab into `chatgpt-xblock` or add course-tab code there.
- Declare no install, test, development, or optional dependency on `chatgpt-xblock`/`chatgptxblock`. Do not import it, vendor it, or copy `ai_endpoint.py`. Port the relevant behavior into this package's own modules.
- Do not import private XBlock methods or create an XBlock runtime or usage ID for the tab.
- No deployment or infrastructure changes.

## 2. Product goal and acceptance criteria

When the course team has configured the feature, an enrolled learner sees **AI Assistant** in the course menu next to Course, Progress, Dates, Discussion, and Instructor. Selecting it opens a dedicated assistant page for that course. `chatgpt-xblock` keeps working on its own with unchanged behavior.

The delivered project must satisfy all of these:

- Native dynamic course tab, exposed through Open edX's `openedx.course_tab` plugin entry point.
- A full LMS page/fragment built on `TabFragmentViewMixin` and Open edX's generic course-tab route. No `frontend-app-learning` changes, no hardcoded MFE menu entry, no external application, no static-tab workaround, no iframe wrapper.
- Tab title exactly **AI Assistant**, `type` `ai_assistant`, priority `45`. No duplicate menu entry when `chatgpt-xblock` is also installed.
- The tab is enabled only when both hold:
  - the user is an authenticated enrolled learner or course staff/instructor;
  - the course configuration is complete enough for a usable request, meaning nonblank `base_url` and `model_name`.
  Use `EnrolledTab` semantics as the baseline.
- The generic course-tab URL and every chat HTTP endpoint enforce authorization server-side. Menu visibility is not authorization. Public-course visibility, knowing the course key, or manipulating request parameters must not expose the assistant to anonymous or unenrolled users.
- Course staff configure the tab only through the course's Advanced Settings. The course needs no unit. Tab requests never consult XBlock settings.
- Multi-turn conversations persist per user and course across page reloads. Learners can load history, ask follow-ups, and explicitly start a new conversation. One user's history is never exposed to another user, and one course's history is never exposed to another course.
- Server-side history is the source of truth for provider calls. Browser-supplied history is never trusted. Stored history, question length, per-message size, and provider payload are bounded by the limits in section 4.
- UX matches the reference XBlock where appropriate:
  - empty state and user/assistant bubbles;
  - sanitized assistant Markdown and plain-text student text;
  - Enter to send, Shift+Enter for a newline;
  - one request at a time, with loading and error states;
  - the question is restored after a recoverable failure;
  - **New conversation** reset with confirmation.
- Works in legacy LMS Chrome and its static-asset environment, with no RequireJS or global-initialization errors.
- No API key, provider URL, internal exception, or sensitive settings JSON appears in HTML, JavaScript, URLs, logs captured by tests, or client responses.
- Provider behavior keeps the reference guardrails:
  - moderation runs before completion;
  - explicit timeout, no automatic retries, bounded `max_tokens`;
  - teaching-assistant system prompt;
  - graceful handling of authentication, timeout, connection, rate-limit, and malformed-response failures.
  When a gateway has disabled its `/moderations` endpoint, fail open exactly as the reference does (`chatgptxblock.py`, moderation block). Every other failure becomes a stable learner-safe error.
- Public course information goes into the system prompt as context, using the reference course-overview approach where it is reusable. Do not claim the tab knows the last unit viewed. Never include instructor-only course content or credentials.
- Configuration, accessibility, security, migrations, tests, installation, dependency pinning, and operational limitations are documented.

## 3. Configuration and independence contract

Operators install only this plugin in the LMS for this feature. `chatgpt-xblock` must not appear in runtime/test dependency metadata, package imports, template/static runtime requests, or installation instructions. The README must not tell operators to install the XBlock or claim the two packages share module state. The two packages may coexist; coexistence is optional.

The tab reads only `other_course_settings["ai_assistant"]`, through a configuration interface owned by this package:

- fetch the course block by course key through supported LMS modulestore APIs;
- read and validate the `ai_assistant` section, with no unit or XBlock layer;
- return explicit, validated error states for incomplete or malformed configuration;
- no SiteConfiguration, Django-settings, environment-variable, or public-OpenAI fallback.

**Shape origin.** The reference's course-level section holds only `base_url` and `api_key`. Its `model_name`, `max_tokens`, `context_text`, and `include_course_overview` are XBlock unit fields. This plugin **extends** the course-level section with those four keys. It does not inherit an existing course-level contract for them.

Full section (copyable example; values are illustrative):

```json
{
  "ai_assistant": {
    "base_url": "https://gateway.example.com/v1",
    "api_key": "sk-course-key",
    "model_name": "provider-model-id",
    "max_tokens": 500,
    "context_text": "You are a helpful teaching assistant. Provide concise, factual answers.",
    "include_course_overview": true
  }
}
```

Each key, with type, rule, and default:

- `base_url` (string). Required, nonblank after strip. Must be `http`/`https` with a host.
- `model_name` (string). Required, nonblank after strip.
- `api_key` (string). Optional, default `""`.
  - An empty key is valid for network-authenticated gateways; use the OpenAI client empty-key behavior shown by the reference.
  - The literal placeholder `your-openai-api-key-here` (reference `PLACEHOLDER_API_KEY`) counts as empty and is never sent.
- `max_tokens` (integer, booleans rejected). Optional, default `500`, valid range `1..4000`.
- `context_text` (string). Optional, default `"You are a helpful teaching assistant. Provide concise, factual answers."`, at most 4000 characters after strip.
- `include_course_overview` (boolean). Optional, default `true`.

Unknown keys are ignored. A section that is missing or not an object, or a required key that is missing or blank, is an "incomplete configuration": the tab is not enabled and the endpoints return a learner-safe "not configured" error. A wrong type or an out-of-range value is a "malformed configuration": the tab is not enabled, the endpoints return a learner-safe error, and the README gives course staff an actionable fix. Never clamp malformed values silently.

Resolution:

```text
Course-tab request (owned by openedx-ai-assistant)
  course ai_assistant only -> validated configuration or explicit error
Existing XBlock behavior remains owned by chatgpt-xblock and is never called.
```

## 4. Limits (fixed; document them and test each one)

- Provider request timeout: 30 s. `max_retries`: 0.
- Question: 1 to 4000 characters after strip. Blank and whitespace-only questions are rejected; oversized ones are rejected, never truncated.
- Stored message: at most 16000 characters each. Assistant replies over the limit are truncated deterministically before storage.
- Stored history: the last 50 messages per `(user, course_key)`; older messages are dropped.
- Provider payload: system prompt, then the last 20 stored history messages, then the new question. Only the roles `system`, `user`, and `assistant`, with server-produced content.
- `max_tokens`: from configuration, `1..4000`, default 500.
- `context_text`: at most 4000 characters.
- Course overview: at most 2500 characters, 30 chapters, 12 subsections per chapter (the reference constants).

## 5. Dependency and compatibility contract

- Python 3.11, Django 5.2. The plugin must install into the ulmo-sms LMS environment defined by `requirements/edx/base.txt` at `EDX_PLATFORM_SHA`.
- The plugin may not declare a dependency that conflicts with that `base.txt`, with one documented exception: `base.txt` pins the legacy `openai==0.28.1` (check the actual pin at `EDX_PLATFORM_SHA`), but the plugin needs the 1.x client API (`OpenAI(...)`, `moderations.create`, `max_retries`). Declare a bounded `openai>=1,<3`. The README must state the conflict and the required upgrade step. The production image already does the same thing for the XBlock (`pip install -U openai` in swissmooc-tutor `sms-build-xblocks.py`).
- A test resolves the plugin's declared dependencies against `base.txt` (pip `--dry-run` or an equivalent resolver report) and proves that `openai` is the only conflict.
- Keep Django/LMS-only imports out of the import paths used for packaging metadata and non-Django tests.
- Distribution artifacts include the Python modules, migrations, templates, static JS/CSS/vendor files, and translations if any are used.

## 6. Required architecture

Keep modules deep and interfaces small. Suggested structure:

```text
openedx_ai_assistant/
  apps.py               # LMS Django AppConfig + PluginURLs registration
  tabs.py               # openedx.course_tab implementation
  fragments.py          # full-page fragment adapter
  urls.py, views.py     # thin, authorized, course-scoped HTTP endpoints
  conversations.py      # application interface: chat / history / reset
  configuration.py      # course Advanced Settings resolution and validation
  providers.py          # OpenAI SDK adapter + moderation/error mapping
  lms.py                # thin adapters over edx-platform APIs (see section 8)
  models.py             # per-user/course persistence
  migrations/, templates/, static/
tests/
```

Names may change if that makes an interface clearer. The responsibilities and boundaries may not disappear.

- Follow edx-platform conventions for `lms.djangoapp` and `PluginURLs`. LMS activation comes from package/AppConfig registration; edx-platform URLs are not edited.
- Use the generic `course_tab_view` for the page. Add only package-owned chat/history/reset URLs.
- HTTP validation and access control are separate from the conversation application interface. The provider SDK stays out of views and JavaScript.
- The configuration resolver is owned by this package. It matches the reference semantics without importing or copying the reference's resolver, instance methods, or modules.
- Persist the minimum data needed per `(user, course_key)` with a Django model and migration. Use the course-key model field appropriate to the target release, with a uniqueness constraint. Store only bounded user/assistant text; never persist API keys.
- Submit, history, and reset must behave predictably under concurrent requests:
  - avoid a naive read-modify-write that loses a newer response;
  - never hold a database transaction lock across a provider request;
  - document the chosen strategy and test the behavior that matters.
- Out of scope: a speculative generic provider framework, an extra settings backend, a large rate-limiting subsystem, an MFE fork, an unrelated design system, a copied XBlock package. Infrastructure-level rate limiting may be documented as follow-up work.

## 7. Implementation plan requirement

Before writing feature code, create and commit `IMPLEMENTATION_PLAN.md` containing:

- the repo/package boundary, with the read-only reference and no XBlock dependency;
- modules, public interfaces, adapters, and seams, including the `lms.py` adapter list and the edx-platform symbol each one wraps (`file:line` at `EDX_PLATFORM_SHA`);
- settings schema, defaults, and validation (from section 3);
- conversation schema, the limits (from section 4), and the concurrency strategy;
- URL and access-control map;
- ordered vertical TDD slices, each with one observable behavior, one failing test, and a minimal implementation target;
- test matrix and environment limitations;
- explicit non-goals, plus the install/migrate/deploy/rollback sequence.

Update the plan when implementation work changes the approach. Where several compliant designs remain, choose the smallest deep module with the best locality and record the choice in the plan.

## 8. Test environment, TDD, and approved public seams

### Environment

The only permitted runtime is Docker with **public images**:

- `python:3.11-slim` for the Python suites;
- `mcr.microsoft.com/playwright/python` (or `mcr.microsoft.com/playwright`) for the DOM suite.

No `docker build` of custom images, no private or `epflcede/*` images, no MongoDB/MySQL, no full edx-platform install. Mount the checkout at `/workspace`, `pip install` only this project's declared dependencies and test extras inside the container, and run from `/workspace`. `~/src/edx-platform` may be mounted read-only for signature checks only; it is never put on `sys.path` for application imports and never used for test discovery. Never mount `~/src/chatgpt-xblock` into a test container.

Ship one documented command (for example `make test` or `scripts/test.sh`) that reproduces the whole suite from a clean checkout.

### LMS seam: adapters plus source-verified fakes

- Each edx-platform symbol the plugin uses (`EnrolledTab`, `TabFragmentViewMixin`, the access/enrollment helpers, modulestore `get_course`, `CourseOverview`, the course-key model field, and so on) is reached through one thin adapter in `lms.py`.
- Tests replace the adapters with fakes. A **signature-verification test** parses the baseline source (the read-only mount of `~/src/edx-platform`, or `git show ${EDX_PLATFORM_SHA}:<path>` output; the recorded SHA is passed to the test) and asserts that every wrapped symbol exists with the parameters the adapter calls. Fakes that drift from the source must fail CI.
- The package ships lightweight Django test settings: SQLite, its own app, and the adapters faked.
- Testing against a real LMS is out of scope. Document it in README and `TEST_RESULTS.md` as a manual post-deploy check. Never claim it was run.

### TDD rules

Work in vertical red -> green slices: one test, just enough implementation to pass it, then the next slice. Keep the actual failing output as evidence. Refactoring belongs to the review phase, apart from small local changes needed to understand the next slice.

Tests use independent expected values and observable behavior. Do not test private methods, do not duplicate implementation formulas in expectations, and do not assert only mock call counts. Fake only external AI/HTTP boundaries and the `lms.py` adapters, never this package's own application modules.

### Approved seams

1. **Packaging and LMS registration**
   - Distribution metadata contains the `openedx.course_tab` `ai_assistant` entry point, `lms.djangoapp` registration, and package data. It has no `chatgpt-xblock`/`chatgptxblock` dependency or import.
   - Tab attributes, link, enablement, and fragment behavior are tested through the public plugin attributes and methods edx-platform consumes.
2. **Course-scoped HTTP interface**
   - Exercise history, ask, and reset through Django test-client requests.
   - Cover: anonymous, unenrolled, learner, staff/instructor, cross-course access, malformed JSON, blank and oversized questions, incomplete and malformed configuration, CSRF enforcement, successful history, and provider failures.
   - Verify persistence and isolation through later requests over this interface, not by inspecting the model directly.
3. **Conversation/provider interface**
   - Exercise the application entry point the views use, with a fake provider adapter.
   - Verify moderation ordering, prompt and course-context construction, the bounded multi-turn payload, persistence after success, failure behavior, and reset.
   - No real network calls or credentials. Test the real OpenAI adapter's mapping of URL, model, empty key, timeout, no retries, and tokens through observable SDK client/request configuration.
4. **Browser DOM interface (Playwright, Chromium)**
   - Load the real shipped HTML template output and the real shipped JS/CSS against a mocked HTTP layer.
   - Cover: initial history and empty state, successful and failed ask, loading/disabled controls, keyboard behavior, reset confirm and cancel, escaping of user text, sanitization of assistant Markdown, malicious HTML/URLs.
   - Include a legacy smoke test: a page that loads RequireJS before the plugin assets shows no console errors.
   - Save a final screenshot under `artifacts/` and commit it.
5. **Independence and installation**
   - Build a wheel and an sdist. Install each into a fresh `python:3.11-slim` container that has never seen `chatgpt-xblock`. Assert `import chatgptxblock` fails, then run imports, configuration tests, and the entry-point registration check there.
   - Scan distribution metadata and the shipped and test source for forbidden XBlock dependencies or imports.
   - Run the dependency-resolution check from section 5.

A skipped test is not proof. `TEST_RESULTS.md` must separate checks run against source-verified fakes from checks that would need a real LMS.

## 9. Required test matrix

At minimum, green results cover:

- A configured learner sees and renders the enabled tab; staff/instructor keep access.
- Anonymous, unenrolled, incomplete-configuration, and malformed-configuration cases do not get an enabled tab.
- Direct unauthorized page/chat/history/reset requests are rejected, even for public courses.
- Learner A cannot read or change learner B's conversation. Course A's settings and history are never used for course B.
- Missing, wrong, malformed, whitespace-only, oversized, and excess-history inputs are rejected or bounded exactly as section 4 says.
- Missing `base_url` or `model_name` gives the documented behavior. A missing or placeholder API key works for network-authenticated gateways.
- Reset with confirmation starts empty; cancelling keeps the history; a reload restores the successful conversation history.
- A provider success persists exactly the new user and assistant messages. A provider or moderation failure adds no fabricated assistant message.
- A disabled moderation endpoint fails open; flagged input is blocked; authentication, timeout, rate-limit, connection, and malformed responses give stable safe errors.
- Stored and provider history are bounded and contain only server-approved roles and content.
- The course prompt contains the expected public data and never credentials or settings JSON.
- User HTML stays text; assistant Markdown is sanitized; settings and request strings cannot inject script.
- Course-only configuration matches section 3. Placeholder and empty-key behavior works without the XBlock installed, and no XBlock unit setting takes part.
- The built wheel/sdist includes the package code and all required non-Python assets and migrations. No copied `ai_endpoint.py`, no `chatgptxblock` import, no XBlock dependency.
- The adapter signature check passes against `EDX_PLATFORM_SHA`.
- The dependency-resolution check against `base.txt` reports only the documented `openai` conflict.

## 10. Security and quality gates

- Every server route checks authorization and that the course matches, not just the menu.
- Browser POSTs keep CSRF protection; no blanket exemption.
- Secrets stay server-side. They are absent from client artifacts, URLs, logs, test output, and commits, and docs never present them as real values.
- Model output is sanitized before rendering. User and config strings go through safe templating/escaping. The provider URL never comes from request parameters.
- Learner errors exclude stack traces, exception classes and messages, endpoints, keys, response headers, and raw provider bodies.
- Question, history, prompt, and token limits are explicit and tested. Empty or unknown provider responses are handled safely.
- Migrations are deterministic, additive, documented, and reversible.
- The UI has form labels, keyboard access, live status/error announcements, buttons with accessible names, responsive layout and scrolling, and no runaway viewport height.
- README covers:
  - installation, declared dependency revisions and compatibility, including the `openai` upgrade note;
  - LMS app/plugin activation, migrations, and restart;
  - rollback;
  - copyable Advanced Settings JSON;
  - when the tab appears;
  - that `chatgpt-xblock` is not required;
  - that no MFE rebuild is needed;
  - the manual real-LMS verification steps.
- The repository has Python packaging metadata, test dependencies and configuration, a documented license decision, a `.gitignore`, and no committed caches, secrets, build artifacts, or environment state.

## 11. Delivery artifacts

`TEST_RESULTS.md`:

- the paths/status/SHAs of the reference checkouts, `BASE_SHA`, and the final commit list;
- exact Docker commands with image tags and digests, dependency versions, and outcomes;
- actual representative red -> green evidence from the vertical slices;
- counts per suite, plus skipped/unavailable checks with reasons;
- which checks ran against source-verified fakes and which real-LMS checks were not run;
- final `git status --short` of all three checkouts, showing the boundaries were respected.

`PR_BODY.md`, following the `pr` skill structure:

```markdown
## Summary

<smallest useful call tree/file tree, independent new project / read-only reference relationship, concise feature description>

## Evidence

- **Before:** <absent-tab baseline or failing test>
  **After:** <passing tests, HTTP/DOM output, screenshot path>

## Merge Danger

**Door:** <one-way or two-way, including the new migration/rollback assessment and the openai upgrade>

**Blast Radius:** <new self-contained plugin, configured course tabs, new conversation table/static assets>
```

Include deployment, migration implications, the configuration needed for menu visibility, an explicit statement that the XBlock is not required, and material limitations, with merge risk stated up front. No celebratory prose.

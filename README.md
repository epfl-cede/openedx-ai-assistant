# openedx-ai-assistant

An Open edX LMS plugin that adds a native **AI Assistant** course tab with
per-user, per-course chat backed by an OpenAI-compatible gateway. Course teams
configure it entirely through the course's Advanced Settings
(`other_course_settings["ai_assistant"]`). Learners see the tab in the course
menu and get a dedicated assistant page; conversation history persists across
page reloads and is isolated per user and per course.

The plugin is self-contained and does **not** require `chatgpt-xblock`.

---

## Installation

Requirements:

- **Python 3.11** (the Open edX ulmo-sms LMS environment).
- **Django 5.2** (pinned as `django==5.2.11` by the platform baseline).
- **`openai>=1,<3`** (the plugin uses the 1.x client API).

Install the distribution into the LMS environment:

```bash
pip install openedx-ai-assistant
```

### `openai` upgrade note

The Open edX `requirements/edx/base.txt` baseline pins the legacy
`openai==0.28.1`, but this plugin needs the 1.x client API (`OpenAI(...)`,
`moderations.create`, `max_retries`). Install the required client upgrade:

```bash
pip install -U "openai>=1,<3"
```

This is a known, documented conflict: `openai` is the **only** dependency that
differs from the base pin. The production image already performs the same
upgrade for the reference XBlock (`pip install -U openai` in swissmooc-tutor
`sms-build-xblocks.py`), so the plugin follows the existing operator practice.

## Activation

Activation is automatic with the installed distribution through the package's
entry points:

- `lms.djangoapp` → `openedx_ai_assistant.apps:AIAssistantConfig`
- `openedx.course_tab` → `openedx_ai_assistant.tabs:AIAssistantTab`

Apply the additive database migration:

```bash
./manage.py lms migrate openedx_ai_assistant
```

Then **restart** the LMS.

## Configuration

Configure a course through **Advanced Settings** → `other_course_settings`, then
paste the `ai_assistant` section (values below are **illustrative**):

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

- `base_url` (string, required, `http`/`https` with a host).
- `model_name` (string, required, nonblank).
- `api_key` (string, optional; the placeholder
  `your-openai-api-key-here` counts as empty and is never sent).
- `max_tokens` (integer, optional, `1..4000`, default `500`).
- `context_text` (string, optional, at most 4000 characters).
- `include_course_overview` (boolean, optional, default `true`).

Unknown keys are ignored. Missing/blank `base_url` or `model_name` is an
**incomplete** configuration; a wrong type or an out-of-range value is a
**malformed** configuration. Malformed values are never silently clamped.

### When the tab appears

The **AI Assistant** tab is enabled only when **both** hold:

1. the requesting user is an authenticated **enrolled** learner or course
   **staff**/instructor; and
2. the course configuration is complete (`base_url` and `model_name` nonblank).

An **incomplete** configuration keeps the tab disabled and returns a
learner-safe "not configured" error from the endpoints. A **malformed**
configuration also keeps the tab disabled and returns a learner-safe error.

**Actionable fix for course staff:** open Advanced Settings, make sure the
`ai_assistant` object has nonblank string `base_url` and `model_name`, use the
correct types shown above, and keep `max_tokens` in `1..4000` and `context_text`
at most 4000 characters. Re-save and reload the course.

## Relationship to `chatgpt-xblock`

`chatgpt-xblock` is **not required** and must not be installed for this feature.
The two packages may **coexist** in the same LMS, but coexistence is optional:
they are independent plugins and **do not share any module state**. This plugin
never imports, vendors, or copies `chatgpt-xblock` code.

## No MFE rebuild

This plugin is a server-rendered native course tab. **No MFE rebuild** (and no
`frontend-app-learning` change) is needed.

## Rollback

The migration is additive-only and reversible:

```bash
./manage.py lms migrate openedx_ai_assistant zero
```

Then **uninstall** the distribution. No MFE rebuild is required. Existing
`chatgpt-xblock` behavior is unaffected.

## Security and limits

- Secrets stay **server-side**: the API key, provider URL, and settings JSON
  never appear in HTML, JavaScript, URLs, logs, or client responses.
- **Moderation** runs before each completion; flagged input is blocked, and a
  disabled `/moderations` endpoint fails open (matching the reference behavior).
- Requests have an explicit 30 s timeout, no automatic retries, and bounded
  payload/history/token **limits**. Question length, stored message size, stored
  history length, provider payload, `max_tokens`, `context_text`, and course
  overview are all bounded.
- Infrastructure-level **rate limiting** is documented as follow-up work and is
  not implemented in this release.

## Testing

The single documented command that reproduces the whole suite from a clean
checkout is:

```bash
scripts/test.sh
```

The suite runs the Python checks, dependency-resolution, packaging/install, and
Playwright DOM checks in public Docker containers. It does **not** run against a
real LMS.

### Manual real-LMS verification

Real-LMS tests are **not run** by the suite; they are a manual **post-deploy**
check only. After deploying to a real LMS, verify:

1. The distribution is installed and the LMS was restarted.
2. The `openedx_ai_assistant` migration applied (`./manage.py lms migrate`).
3. An enrolled learner (and staff) with a complete `ai_assistant` configuration
   sees the **AI Assistant** tab and can load history, ask, and reset.
4. Anonymous and unenrolled users cannot reach the tab or the chat endpoints.
5. An incomplete or malformed configuration keeps the tab disabled and returns a
   learner-safe error.
6. `chatgpt-xblock`, when present, keeps working unchanged.

## License

AGPL-3.0.

# openedx-ai-assistant

Open edX LMS plugin that adds an **AI Assistant** course tab. Enrolled learners and course staff get a per-user, per-course chat backed by an OpenAI-compatible gateway that the course team configures in the course's Advanced Settings (`other_course_settings["ai_assistant"]`).

- Native dynamic course tab (`openedx.course_tab` entry point `ai_assistant`), rendered as a full LMS page by Open edX's generic course-tab view. No MFE fork, no iframe, no static tab.
- Conversations persist per user and course across page reloads; learners can start a new conversation at any time.
- Standalone: `chatgpt-xblock` is not required. This package does not depend on it, import it, or read XBlock settings. The two can be installed side by side; the XBlock keeps its own behaviour and this plugin never calls it.

License: AGPL-3.0 (see `LICENSE`).

## Compatibility and dependencies

Target: Open edX `open-release/ulmo-sms.master` (Python 3.11, Django 5.2; verified against edx-platform `83d5f8ad8406100c592860326a9b41d0d1ab5933`, which pins `django==5.2.11`).

Declared runtime dependencies (`pyproject.toml`):

| requirement | ulmo-sms `requirements/edx/base.txt` pin |
|---|---|
| `Django>=5.2,<6.0` | `django==5.2.11` |
| `openai>=1,<3` | `openai==0.28.1` (**conflict**, see below) |
| `edx-opaque-keys[django]>=2.5` | `edx-opaque-keys[django]==3.0.0` |
| `web-fragments>=2.0` | `web-fragments==3.1.0` |
| `Markdown>=3.4` | `markdown==3.9` |
| `nh3>=0.2.14` | `nh3==0.3.1` |

The LMS pins the legacy `openai==0.28.1`, but this plugin uses the 1.x client API (`OpenAI(...)`, `moderations.create`, `max_retries`). That pin is the only conflict with `base.txt`; the test suite resolves the declared dependencies against `base.txt` and checks it. Operators must upgrade `openai` after installing the plugin (see [Installation](#installation)). Production images that already run `pip install -U openai` for other plugins satisfy this.

## Installation

Install into the Python environment of both the LMS and Studio (CMS), which usually means the same image:

```bash
pip install openedx-ai-assistant
pip install -U "openai>=1,<3"   # replaces the LMS pin openai==0.28.1 (documented conflict)
```

Then:

1. No edx-platform settings or URL changes are needed. The `lms.djangoapp` entry point adds the Django app and its URLs (`/ai_assistant/...`); the `openedx.course_tab` entry point adds the tab type.
2. Create the conversation tables: `./manage.py lms migrate openedx_ai_assistant`. The migration `0001_initial` only adds two tables (`openedx_ai_assistant_conversation`, `openedx_ai_assistant_message`) and is reversible.
3. Collect the plugin's static files (`static/openedx_ai_assistant/assistant.js`, `assistant.css`): `./manage.py lms collectstatic` (or your image build's usual static-asset step).
4. Restart the LMS and Studio processes so the new app, URLs and tab type are loaded.
5. Configure a course (next section).

No MFE rebuild is needed: the learning MFE already shows dynamic course tabs returned by the LMS course metadata API.

## Course configuration (Advanced Settings)

Course staff configure the assistant only through the course's Advanced Settings, field **Other Course Settings**. Studio shows that field only when `FEATURES['ENABLE_OTHER_COURSE_SETTINGS']` is `True` in the Studio (CMS) settings; operators enable it once per site. No unit or XBlock is needed in the course, and no site, Django-settings or environment-variable fallback exists.

Copy this into **Other Course Settings** (merge it with any keys already there) and replace the illustrative values:

```json
{
  "ai_assistant": {
    "base_url": "https://gateway.example.com/v1",
    "api_key": "replace-with-the-course-gateway-key",
    "model_name": "provider-model-id",
    "max_tokens": 500,
    "context_text": "You are a helpful teaching assistant. Provide concise, factual answers.",
    "include_course_overview": true
  }
}
```

Changes apply on the next request; no restart is needed (the course overview used in the AI's instructions is cached for up to an hour).

### Settings reference

| key | type | rule | default |
|---|---|---|---|
| `base_url` | string | required; nonblank; an `http` or `https` URL with a host (the gateway's OpenAI-compatible API root, e.g. ending in `/v1`) | none |
| `model_name` | string | required; nonblank | none |
| `api_key` | string | optional; leave empty for network-authenticated gateways (the client then sends `EMPTY`); the Studio placeholder `your-openai-api-key-here` counts as empty and is never sent | `""` |
| `max_tokens` | integer (not a boolean) | 1 to 4000 | `500` |
| `context_text` | string | at most 4000 characters after trimming; blank means the default | `"You are a helpful teaching assistant. Provide concise, factual answers."` |
| `include_course_overview` | boolean | adds public course information to the AI's instructions | `true` |

Unknown keys are ignored. `null` for an optional key means "use the default". The API key stays on the server: it is never sent to the browser, put in URLs, logged, or stored with conversations.

### Fixing configuration errors

The tab is hidden and every chat request is refused until the section is valid. Learners see one of two messages:

- "The AI Assistant is not configured for this course yet." (incomplete): the `ai_assistant` section is missing or is not a JSON object, or `base_url` or `model_name` is missing, `null` or blank. Fix: add the section with both keys.
- "The AI Assistant is unavailable because of a course configuration problem. Please contact the course team." (malformed): a value has the wrong type or is out of range. Values are never clamped or coerced; correct the value:

| key | malformed when | fix |
|---|---|---|
| `base_url` | not a string, or not an `http`/`https` URL with a host | use the full gateway URL, e.g. `"https://gateway.example.com/v1"` |
| `model_name` | not a string | quote the model id: `"provider-model-id"` |
| `max_tokens` | not an integer (`"500"`, `500.0`, `true`), or outside 1 to 4000 | use an unquoted whole number such as `500` |
| `context_text` | not a string, or longer than 4000 characters | shorten the text, or remove the key to use the default |
| `include_course_overview` | not a boolean (`"true"`, `1`) | use unquoted `true` or `false` |

A wrong or expired `api_key` is not a configuration error: the gateway rejects it and learners see "The AI service rejected the course's credentials. Please contact the course team." Fix the key in the same section.

## When the tab appears

The **AI Assistant** tab (type `ai_assistant`, priority 45, between Course/Progress/Dates/Discussion and Instructor) appears for a user when both hold:

- the user is signed in and enrolled in the course, or is course staff or an instructor (the platform's `EnrolledTab` rule);
- the course's `ai_assistant` section is valid, with nonblank `base_url` and `model_name`.

It is hidden for anonymous users, unenrolled users (also in public courses), and courses with an incomplete or malformed section. Menu visibility is not the access check: the tab page (`/courses/<course_id>/tab/ai_assistant/`) and the history, ask and reset endpoints (`/ai_assistant/courses/<course_id>/...`) each re-check membership and configuration on the server. Deprecated slash-separated course keys are not supported. The tab is dynamic: it is computed per request and never stored in a course's tab list.

The page shows a disclaimer that answers are AI-generated. With `include_course_overview`, the AI's instructions also contain the course name, dates, about-page description and instructors, and the titles of the chapters and subsections every learner can see (staff-only, hidden, not yet released, and content group or cohort restricted ones are skipped; unit content is never sent). The assistant does not know which unit the learner last viewed.

## Limits

| limit | value |
|---|---|
| provider request | timeout 30 s per call (moderation, then completion), `max_retries` 0; the browser gives up after 75 s |
| question | 1 to 4000 characters after trimming; blank questions are rejected, longer ones are rejected (never truncated) |
| stored message | at most 16000 characters; longer assistant replies are truncated before storage |
| stored history | the last 50 messages per user and course; older messages are dropped |
| provider payload | one system message (`context_text` plus the course overview), the last 20 stored messages, then the new question; roles `system`, `user`, `assistant` only, all built on the server |
| `max_tokens` | from the course setting, 1 to 4000, default 500 |
| `context_text` | at most 4000 characters |
| course overview | at most 2500 characters, 30 chapters, 12 subsections per chapter (about-page items at most 500 characters each); cached for one hour per course |

The browser sends only the new question; history always comes from the database. There is no per-user rate limit in the plugin; add one at the gateway or reverse proxy if needed.

## Behaviour and data

- **Moderation** runs on each question before the completion. Flagged questions are refused and nothing is stored. If the gateway has no moderation endpoint (HTTP 403, 404, 405 or 501), the question is answered without moderation, as in the reference XBlock.
- **Provider failures** (authentication, timeout, connection, rate limit, empty or invalid response) give a fixed learner-safe message; the question stays in the input box and no assistant message is stored.
- **Rendering**: assistant answers are Markdown rendered and sanitized on the server (no scripts, event handlers, images, or non-`http`/`https`/`mailto` links); learner text is always shown as plain text.
- **Storage**: one conversation row per (user, course) plus append-only message rows (role and text only). The rows are deleted if the Django user row is deleted, but Open edX account retirement keeps (and scrubs) that row, so a retired learner's conversations stay until deleted by hand (see [Known limitations](#known-limitations)). **New conversation** deletes the messages after a confirmation.
- **Concurrency**: no database transaction or lock is held while the provider answers. Answers are appended (never overwritten) under a short row lock, so two concurrent questions are both kept. A reset bumps a counter; an answer that arrives after a reset is discarded and the learner is asked to ask again.
- **Accessibility**: labelled question box, keyboard use (Enter sends, Shift+Enter adds a line), live status and error announcements, named buttons, a bounded scrolling transcript, and a layout that works on small screens.

## Logging

The plugin logs provider failures as `openedx_ai_assistant provider failure code=<code> course=<course_key>`, without exception text, URLs, keys or response bodies. At INFO level and above, the gateway URL does not appear in logs.

At DEBUG level, the `openai` and `httpx`/`httpcore` libraries log request details themselves, including the gateway URL and the prompt payload (with learner questions). Keep the `openai`, `httpx` and `httpcore` loggers at INFO or higher in production.

## Known limitations

- **Account retirement**: the plugin does not listen to the platform's `USER_RETIRE_LMS_MISC` retirement signal, so retiring a learner does not delete their stored questions and answers. Delete them by user id after the retirement: `./manage.py lms shell -c "from openedx_ai_assistant.models import Conversation; Conversation.objects.filter(user_id=<user_id>).delete()"` (the messages are deleted with the conversation).
- **No per-user rate limit** in the plugin; add one at the gateway or reverse proxy.
- **No translations**: learner-facing text is English; the template strings are marked for translation but no catalogs are shipped.
- **Course overview freshness**: the overview is cached for one hour per course, so newly released or renamed chapters reach the AI's instructions up to one hour later.
- **Not tested against a real LMS** by `scripts/test.sh`; see the manual checks below.

## Rollback

- To turn the assistant off for one course, remove the `ai_assistant` section from **Other Course Settings**. The tab disappears and the endpoints refuse requests on the next request; stored conversations are kept.
- To remove the plugin:
  1. `./manage.py lms migrate openedx_ai_assistant zero` (drops both tables; this deletes all stored conversations and cannot be undone).
  2. `pip uninstall openedx-ai-assistant`.
  3. Restore the previous `openai` version if nothing else needs 1.x (for example `pip install "openai==0.28.1"`).
  4. Restart the LMS and Studio.

No MFE rebuild and no edx-platform change is needed either way.

## Manual verification in a real LMS

The automated suite runs against source-verified fakes of the edx-platform APIs. These checks need a real LMS and are not run by `scripts/test.sh`; do them after each deployment:

1. Configure a test course as above. Signed in as an enrolled learner, the course menu shows **AI Assistant** after Discussion and before Instructor, in both the learning MFE and the legacy courseware.
2. Open the tab: the page loads with the plugin CSS/JS (no 404 for `openedx_ai_assistant/assistant.js` or `assistant.css`) and no errors in the browser console.
3. Ask a question: an answer appears; reload the page: the conversation is still there.
4. Click **New conversation**, cancel (history kept), then confirm (history empty after a reload).
5. As course staff, the tab is visible and works.
6. As an unenrolled user (also in a public course) and when signed out, the tab is not shown, and opening `/courses/<course_id>/tab/ai_assistant/` or `/ai_assistant/courses/<course_id>/history/` directly is refused.
7. Remove `base_url` from the section: the tab disappears; restore it.
8. Check the LMS logs for the request: no API key or gateway URL at the configured log level.
9. If `chatgpt-xblock` is installed, an existing XBlock unit still works and the menu shows exactly one **AI Assistant** entry.

## Development and tests

One command, `scripts/test.sh`, runs every suite in Docker with public images only (`python:3.11-slim`, `mcr.microsoft.com/playwright/python`); no local Python or Node is needed:

```bash
scripts/test.sh
```

It exports the needed edx-platform files at the baseline commit from `~/src/edx-platform` (override with `EDX_PLATFORM_DIR` and `EDX_PLATFORM_SHA`), then runs the Python suite (configuration, signature checks of the platform adapters, HTTP endpoints, provider mapping, migrations, dependency resolution against `base.txt`), builds the wheel and sdist and installs each into a fresh container without `chatgpt-xblock`, and runs the Playwright DOM suite (including a RequireJS legacy smoke test). Logs and JUnit XML go to `artifacts/test/`. The dependency-resolution test needs network access to PyPI.

Design and slice history: `IMPLEMENTATION_PLAN.md`. Product contract: `SPEC.md`.

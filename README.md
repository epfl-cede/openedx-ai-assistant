# openedx-ai-assistant

`openedx-ai-assistant` is an independent Open edX LMS plugin. It adds an **AI Assistant** course tab, a native LMS chat page, and per-user/per-course persistent conversations backed by an OpenAI-compatible gateway. Course teams configure it only through Studio Advanced Settings; no unit is needed.

The optional `chatgpt-xblock` package is not required. The two packages do not share configuration or conversation state. No MFE rebuild is needed.

## License

The project is licensed under the MIT License; see `LICENSE`. Bundled browser assets retain their own license notices.

## Compatibility and dependencies

The target is Python 3.11, Django 5.2.11, and the Ulmo LMS baseline at edx-platform commit `83d5f8ad8406100c592860326a9b41d0d1ab5933`. The declared dependencies are:

- `Django==5.2.11`, matching `requirements/edx/base.txt` at that commit;
- `openai>=1,<3`, required for the `OpenAI(...)` 1.x/2.x client API, moderation support, timeout, and disabled retries.

The same pinned `base.txt` declares `openai==0.28.1`. **This is an intentional process-wide dependency conflict and the only declared conflict.** Installing this plugin requires an operator-controlled upgrade to `openai>=1,<3`; assess every other Python consumer in that LMS environment before upgrading. Coexistence with legacy consumers of the 0.28.1 API is not guaranteed.

## Install, activate, migrate, and restart

1. Build or obtain the release wheel. To build both distribution formats with the supported public runtime, run from a checkout:

   ```sh
   mkdir -p dist
   docker run --rm -v "$PWD:/workspace" -w /workspace \
     ghcr.io/astral-sh/uv:python3.11-bookworm-slim uv build
   ```

2. In the LMS Python 3.11 environment, install the wheel and explicitly apply the bounded client upgrade:

   ```sh
   uv pip install /path/to/openedx_ai_assistant-0.1.0-py3-none-any.whl
   uv pip install 'openai>=1,<3'
   ```

   Installing the plugin does not require any other assistant package.

3. The `lms.djangoapp` and `openedx.course_tab` entry points activate the app, plugin URLs, and tab when the LMS plugin discovery runs. Do not add a custom LMS URL or MFE route.
4. Apply the additive migration and collect the shipped static assets:

   ```sh
   python manage.py lms migrate openedx_ai_assistant
   python manage.py lms collectstatic --noinput
   ```

5. Restart the LMS using the site's normal process supervisor. Configure the course as described below. The tab appears only for authenticated enrolled learners and course staff/instructors when the configuration is valid and has nonblank `base_url` and `model_name` values. Public-course visibility is not sufficient. The default `staff_only` rollout additionally limits the assistant to global staff, superusers, and course staff/instructors.

## Course-team configuration

Course staff configure the assistant through the course's **Advanced Settings**, field Other Course Settings. Studio shows that field only when FEATURES['ENABLE_OTHER_COURSE_SETTINGS'] is True in the Studio (CMS) settings. Set the `ai_assistant` value. A complete copyable value, shown with illustrative non-secret values, is:

```json
{
  "ai_assistant": {
    "base_url": "https://gateway.example.com/v1",
    "api_key": "sk-course-key",
    "model_name": "provider-model-id",
    "max_tokens": 500,
    "context_text": "You are a helpful teaching assistant. Provide concise, factual answers.",
    "include_course_overview": true,
    "staff_only": true
  }
}
```

Store real keys only in this server-side course setting through the site's authorized configuration workflow. Do not place keys in course content, URLs, tickets, screenshots, or source control.

| Key | Type, requirement, and default |
| --- | --- |
| `base_url` | Required nonblank string. An `http` or `https` URL with a host; routed only from this course setting. |
| `model_name` | Required nonblank string containing the provider model identifier. |
| `api_key` | Optional string, default `""`. Empty is valid for a network-authenticated gateway. `your-openai-api-key-here` is treated as empty and is never sent. |
| `max_tokens` | Optional integer (not boolean), default `500`, range `1..4000`. |
| `context_text` | Optional string, stripped, default `You are a helpful teaching assistant. Provide concise, factual answers.`; maximum 4000 characters. |
| `include_course_overview` | Optional boolean, default `true`. Includes bounded public course name, organization, chapter, and subsection names in the system prompt. |
| `staff_only` | Optional boolean, default `true`. When `true`, only global staff, superusers, and course staff/instructors can see or use the assistant. Set to `false` to open it to every authenticated enrolled learner who otherwise has course access. |

For the initial limited rollout, leave `staff_only` omitted or set it to `true`. After validation, change it to `false` in the course's Advanced Settings to enable the assistant for everybody with normal learner access. This flag does not grant access to anonymous or unenrolled users.

Unknown keys are ignored. A missing section/value or whitespace-only required value makes the configuration **incomplete**. Wrong types, an invalid URL, an out-of-range token count, or overlong context make it **malformed**. In either case the tab is hidden and direct API requests return a learner-safe configuration error. Correct the indicated Advanced Setting and save the course; values are never silently clamped. There is no public-OpenAI, environment-variable, SiteConfiguration, Django-settings, or XBlock-unit fallback.

Learners can send a question with Enter, insert a newline with Shift+Enter, reload to retrieve server-side history, and use **New conversation** after confirmation to clear their own history for that course. The page always explains the retention and context limits, warns as history approaches its cap, and removes the oldest displayed exchange when a new exchange exceeds that cap. Assistant Markdown is sanitized and learner text is rendered as plain text. Inline `$...$` and single-line or multiline `$$...$$` TeX math are typeset with vendored KaTeX 0.16.22, including MathML for accessibility; code spans and fenced code remain literal. KaTeX runs with `trust: false`, uses only package-owned assets and fonts, and includes its MIT license under `openedx_ai_assistant/static/openedx_ai_assistant/vendor/katex/`.

## Security and request limits

- The generic page and all history, ask, and reset routes independently enforce authentication plus enrollment or staff access, course configuration, and the `staff_only` rollout policy. POST requests retain Django CSRF protection.
- Only the server reads provider configuration. Credentials, provider URLs, raw provider responses, exception details, and settings JSON are excluded from HTML, JavaScript, client errors, and application log messages used here.
- Moderation precedes completion. The provider timeout is 30 seconds, automatic retries are disabled (`max_retries=0`), and completion tokens are bounded by `max_tokens`. A gateway's disabled moderation endpoint (403) fails open; flagged prompts and all other moderation/provider failures return stable safe errors. No fabricated assistant reply is stored after failure.
- A stripped question must contain 1–4000 characters; oversized input is rejected, not truncated. Assistant replies are deterministically truncated to at most 16000 characters before storage.
- Reads retain the last 50 messages per user and course. A provider request contains the system prompt, the last 20 messages stored when the request began, and the new question. Browser-supplied history and roles are never trusted.
- Public overview context is limited to 2500 characters, 30 chapters, and 12 subsections per chapter. Only what every enrolled learner can see in the outline is used: staff-only, hidden-from-table-of-contents, unreleased, and content-group/cohort-restricted chapters and subsections are excluded. Assistant output is sanitized in the browser.
- Concurrent successful completions append under a short row lock after the provider call; no database transaction/lock spans network activity. Reset increments a generation so a late response cannot repopulate a reset conversation.

Operators must provide TLS-appropriate gateway networking, DNS, credentials or network authentication, availability monitoring, backups, and ordinary LMS static/media operations. Infrastructure-level request rate limiting is not included and is recommended for exposed production deployments. Conversations contain learner/provider text; apply the platform's retention and privacy policies to the new tables and backups.

## Migration and Rollback

Migration `0001_initial` adds only the conversation and message tables and their constraints/indexes. It is deterministic, contains no secrets, and is reversible. Reversing it deletes the conversation data in those tables.

For a code rollback, stop the plugin release, install the previous LMS application release, and restart LMS. Its unused additive tables can remain. Rolling back application code does **not** automatically restore the process-wide OpenAI 0.28.1 pin; separately assess and revert that dependency only when compatible with all installed consumers.

If schema removal is specifically required, first stop every release using the plugin, back up the database, then run:

```sh
python manage.py lms migrate openedx_ai_assistant zero
```

Do not reverse the migration while a newer release still needs the tables. Restore from the site backup if removed conversation data must be recovered.

## Development

Install [uv](https://docs.astral.sh/uv/), then create the locked Python 3.11 environment and development tools:

```sh
make sync
```

Run the formatter/import sorter and the non-mutating checks with:

```sh
make format
make check
```

`make check` runs Ruff linting and formatting checks plus Django's `makemigrations --check`. `make build` builds the wheel and source distribution with `uv build`; `make lock` updates `uv.lock` after dependency changes.

## Tests

From a clean checkout with Docker, run the complete suite with one command:

```sh
make test
```

`make test` runs Python 3.11 tests, builds and checks wheels/sdists, verifies their dependency metadata, installs each artifact in its own fresh Python 3.11 environment with the reference XBlock absent, and then runs Playwright Chromium DOM tests. It uses no edx-platform checkout, MongoDB, MySQL, or full edx-platform installation. Focused targets run one layer at a time:

```sh
make test-unit          # Python tests only: no browser, no built-artifact installs
make test-distribution  # wheel/sdist metadata and isolated install checks
make test-browser       # Playwright Chromium tests
make shell              # interactive shell in the test image
```

Test dependencies are declared by the `test` extra and locked in `uv.lock`; all containerized Python dependency installation uses uv. Both application and Playwright tests run in Python 3.11 virtual environments selected by `.python-version`.

All container orchestration lives in `docker-compose.yml`; the `tests` and `browser` services build local test-only images from the pinned public base images. Docker caches system packages and locked Python dependencies in image layers, so subsequent runs reinstall only the current plugin instead of the full toolchain. The build output is quiet and the only per-run install line is that plugin. Downloads use the persistent `openedx-ai-assistant-uv-cache` Docker volume (`make uv-cache` creates it; `UV_LINK_MODE=copy` avoids hardlink warnings between that volume and the container filesystem). Artifacts are built once per run. Delete the two local `openedx-ai-assistant-*-test` images when intentionally rebuilding the complete toolchain from scratch.

Application tests use SQLite, fake providers, and lightweight LMS adapter fakes. Distribution checks build fresh isolated environments and also run installed-artifact smoke checks in fresh containers. No real provider credentials or network calls are used.

## Manual real-LMS verification

Automated tests do not run a live LMS. **A real-LMS deployment check has not run** and remains required after deployment:

1. Confirm the installed app and `ai_assistant` tab entry points are discovered, migration state is applied, and static files load without RequireJS console errors.
2. As course staff, save valid Advanced Settings. Confirm exactly one AI Assistant tab appears beside native tabs and that no unit or MFE change is needed.
3. With `staff_only: true`, verify an enrolled learner cannot see the tab or directly load the page or history/ask/reset routes, while global staff, a superuser, course staff, and an instructor can. Then set `staff_only: false`; as an enrolled learner, open the generic course-tab URL, ask and answer follow-ups, reload to verify history, and confirm/cancel New conversation behavior. Verify keyboard labels/status announcements and a narrow viewport.
4. Verify anonymous and unenrolled users cannot directly load the page or history/ask/reset routes in either rollout mode, including for a public course. Verify staff/instructor access and isolation between two learners and two courses.
5. Exercise incomplete and malformed settings, empty/placeholder-key gateway authentication, provider authentication/timeout/rate-limit/connection/malformed failures, moderation blocking, and a disabled moderation endpoint. Inspect client responses and logs for secrets, provider URLs, raw responses, and settings JSON.
6. Confirm overview prompts contain only expected public course information and that any separately installed legacy XBlock retains its own behavior.
7. Practice the code/dependency rollback and, only on a disposable backup-protected environment, migration reversal.

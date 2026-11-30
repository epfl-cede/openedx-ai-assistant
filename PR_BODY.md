## Merge risk

One-way additive door: a single new migration `0001_initial` (reversible via
`migrate openedx_ai_assistant zero`) and a self-contained plugin with no XBlock
dependency. The one operator-visible dependency change is the documented
`openai` upgrade (`base.txt` pins `openai==0.28.1`; the plugin declares
`openai>=1,<3`). Details in Merge Danger below.

## Summary

`openedx-ai-assistant` is a new, self-contained Open edX LMS plugin (package
`openedx_ai_assistant`) that adds a native **AI Assistant** course tab plus
per-user/per-course chat endpoints. It is independent of the read-only
`chatgpt-xblock` reference: no dependency, import, or vendored resolver.

File tree / call tree:

- `openedx_ai_assistant/tabs.py` — `AIAssistantTab` (`type=ai_assistant`,
  title **AI Assistant**, priority `45`), enabled only for authenticated
  enrolled-or-staff users with complete `base_url` + `model_name`.
- `openedx_ai_assistant/fragments.py` — full-page `TabFragmentViewMixin`
  fragment rendering the shipped template/static assets.
- `openedx_ai_assistant/urls.py` + `views.py` — course-scoped `history/`,
  `ask/`, `reset/` JSON endpoints with server-side authorization.
- `openedx_ai_assistant/access.py` — the single authorization rule
  (authenticated AND enrolled-or-staff AND course match).
- `openedx_ai_assistant/configuration.py` — course Advanced Settings
  (`other_course_settings["ai_assistant"]`) resolution + validation.
- `openedx_ai_assistant/conversations.py` — `chat` / `history` / `reset`
  application interface (server-truth history).
- `openedx_ai_assistant/providers.py` — OpenAI SDK adapter + moderation +
  stable learner-safe error mapping.
- `openedx_ai_assistant/lms.py` — the only module importing edx-platform
  (thin adapters).
- `openedx_ai_assistant/models.py` + `migrations/0001_initial.py` —
  `Conversation` + `ConversationMessage` persistence.
- `static/`, `templates/` — shipped browser UI (no RequireJS, no MFE).

## Evidence

- **Before:** no native tab — the absent-tab baseline and the 28 slice red logs
  under `artifacts/tdd/slice-01.log` … `slice-28.log` (missing metadata/entry
  points, missing module, missing route, pre-asset template, etc.).
  **After:** full suite green via `scripts/test.sh` — Python **222 passed /
  0 failed / 0 skipped** (independence + security scans included), DOM
  **12 passed / 0 failed / 0 skipped** (Playwright/Chromium), dependency
  resolution **passed** (only `openai` conflicts with `base.txt`), packaging
  build + fresh-install **passed**. Browser screenshot:
  `artifacts/dom-slice-20.png`.

## Merge Danger

**Door:** one-way (additive). The new `0001_initial` migration creates the
`Conversation`/`ConversationMessage` tables and is reversible via
`./manage.py lms migrate openedx_ai_assistant zero`. No data migration, no
backfill, no destructive change. The one dependency conflict is the documented
`openai` upgrade: `base.txt` pins `openai==0.28.1`; the plugin declares
`openai>=1,<3`, so operators must `pip install -U "openai>=1,<3"`.

**Blast Radius:** a new self-contained plugin (entry points
`openedx.course_tab` + `lms.djangoapp`); the **AI Assistant** tab appears only
on configured courses for enrolled-or-staff users; a new
`Conversation`/`ConversationMessage` table and shipped static assets. No
edx-platform or MFE files are changed.

## Deployment

1. `pip install openedx-ai-assistant` (then `pip install -U "openai>=1,<3"`).
2. `./manage.py lms migrate openedx_ai_assistant`.
3. Restart the LMS (entry points activate automatically; no MFE rebuild).

## Migration implications

Additive and reversible (`migrate openedx_ai_assistant zero`); no destructive
or data-migration steps. Rollback = migrate to zero + uninstall.

## Configuration for menu visibility

The **AI Assistant** tab is visible only when **both** hold:

1. the user is an authenticated **enrolled** learner or course
   **staff**/instructor; and
2. `other_course_settings["ai_assistant"]` has nonblank `base_url` and
   `model_name` (complete configuration).

Incomplete or malformed configuration keeps the tab hidden and the endpoints
return learner-safe errors. Copyable Advanced Settings JSON is in `README.md`.

## `chatgpt-xblock` not required

`chatgpt-xblock` is **not required** and must not be installed for this
feature. The two packages may coexist but are independent and share no module
state.

## Limitations

Real-LMS integration (course_tab_view rendering, modulestore/enrollment/staff,
real gateway/moderation, real MySQL/MongoDB persistence, real migration
apply/rollback) is **not run** by the automated suite; it remains a manual
post-deploy check documented in `README.md`.

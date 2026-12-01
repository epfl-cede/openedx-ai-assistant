Merge risk: low for the platform (new self-contained plugin, no edx-platform change), with two deploy-time obligations: the operator must upgrade `openai` past the LMS pin `openai==0.28.1`, and must run one new additive, reversible migration. Real-LMS integration has not been run; it is a manual post-deploy check.

## Summary

A new standalone package, `openedx-ai-assistant`. It adds an **AI Assistant** course tab to the Open edX LMS (`open-release/ulmo-sms.master`, verified against edx-platform `83d5f8ad8406100c592860326a9b41d0d1ab5933`). Enrolled learners and course staff get a per-user, per-course chat with an OpenAI-compatible gateway, configured per course in Advanced Settings → Other Course Settings → `ai_assistant`.

`~/src/edx-platform` and `~/src/chatgpt-xblock` were used read-only as references and were not modified. **The XBlock is not required.** This package does not depend on it, import it or vendor it, and the wheel and sdist suites pass in containers where it is absent.

```
pyproject.toml           entry points: openedx.course_tab ai_assistant, lms.djangoapp openedx_ai_assistant
openedx_ai_assistant/
  tabs.py                AiAssistantTab (EnrolledTab + TabFragmentViewMixin; priority 45; enabled = access rule + valid config)
  fragments.py           tab page; re-authorizes on every request (Http404)
  urls.py / views.py     /ai_assistant/courses/<course_id>/{history,ask,reset}/  (JSON, CSRF, server-side auth)
  access.py              the single authorization rule (platform EnrolledTab.is_enabled + config)
  configuration.py       parse/validate other_course_settings["ai_assistant"]
  conversations.py       history / ask / reset (append-only, reset epoch, gateway call outside transactions)
  providers.py           openai 1.x client: moderation, then completion; learner-safe error mapping
  course_overview.py     public course overview for the system prompt (cached 1 h)
  rendering.py           server-side Markdown + nh3 sanitizing
  errors.py              error code -> (HTTP status, learner message) table
  models.py, migrations/0001_initial.py   Conversation, Message
  lms.py                 the only edx-platform importer (adapters)
  templates/, static/    page template, assistant.js / assistant.css (no vendored JS)
scripts/test.sh          single test command (Docker, public images)
```

Request path: tab click → generic `course_tab_view` → `AiAssistantFragmentView` (re-authorizes) → browser JS → `views.ask` → `access.authorize` → `conversations.ask` → `providers.reply` (moderation, then completion) → stored messages → sanitized HTML back to the page.

## Evidence

- **Before:** at `BASE_SHA` `347587b0439c2102dda21ad1444bd49e8e1e2a81` the repo held only `PROMPT.md`, `SPEC.md` and a stub `README.md`, so there was no `ai_assistant` tab type. Every slice started from a failing test; the red output is in `artifacts/tdd/<slice>.log`, e.g. `tab-enablement.log` (`FAILED tests/test_tab.py::test_disabled_for_unenrolled_user`).
  **After:** `scripts/test.sh` exits 0 on the final code (`67bef51`; verification commit `1e99f1f`): Python 371, installed wheel 100, installed sdist 100, DOM (Playwright Chromium) 45, i.e. **616 passed, 0 failed, 0 skipped**. Logs and JUnit files are in `artifacts/test/`, the details in `TEST_RESULTS.md`, and the screenshot in `artifacts/ai-assistant.png`. The LMS APIs are source-verified fakes: `tests/test_lms_signatures.py` checks them against files exported from edx-platform at `83d5f8a`.
- **Review:** separate Standards and Spec reviews ran in two rounds. Round 1 failed both gates (S1, S2, ST-1, ST-2 required fixes) and was fixed in one round. In round 2 both gates passed with no new findings. Kept judgment calls are justified in `REVIEW.md`.

## Merge Danger

**Door:** two-way, with one caveat.
- The migration `0001_initial` only adds `openedx_ai_assistant_conversation` and `openedx_ai_assistant_message`. It is reversible (the `zero` → forward round trip is tested), but `migrate openedx_ai_assistant zero` deletes all stored conversations.
- The `openai` upgrade (`pip install -U "openai>=1,<3"`) replaces the LMS pin `openai==0.28.1`. It is the only conflict with `requirements/edx/base.txt`, and the resolver test checks this. Anything else in the image that still uses the 0.x `openai` API breaks; rollback is `pip install "openai==0.28.1"` once the plugin is removed.

**Blast Radius:** a new self-contained plugin. It changes nothing in edx-platform and needs no MFE rebuild. It affects only courses whose `ai_assistant` section is valid. It adds the new conversation tables and the static assets `openedx_ai_assistant/assistant.{js,css}`.

### Deployment

1. Install into the LMS and CMS environment: `pip install openedx-ai-assistant` and `pip install -U "openai>=1,<3"`.
2. Run `./manage.py lms migrate openedx_ai_assistant`.
3. Run `./manage.py lms collectstatic`.
4. Restart the LMS and Studio.

### Menu visibility

The tab appears only when both conditions hold:
- `FEATURES['ENABLE_OTHER_COURSE_SETTINGS'] = True` in Studio, so course teams can edit the field;
- the course has a valid `ai_assistant` section with nonblank `base_url` and `model_name`.

Even then it shows only to signed-in enrolled learners or course staff. Menu visibility is not the access check: the page and all endpoints re-check access on the server.

### Limitations

- **Not run:** real-LMS integration. This covers menu placement in the MFE and legacy courseware, collectstatic serving, a real ask/reload/reset, staff access, refusal for unenrolled and anonymous users, hiding on incomplete config, log content, and coexistence with an installed chatgpt-xblock. These are manual checks; see README "Manual verification in a real LMS".
- **Account retirement:** retirement does not delete stored conversations (there is no `USER_RETIRE_LMS_MISC` receiver). The README gives a manual deletion command.
- **No rate limiting or translations:** there is no per-user rate limit in the plugin, and there are no translation catalogs.
- **Overview cache:** the course overview is cached for one hour, so changes to chapters reach the prompt up to an hour late.
- **DEBUG logging:** at DEBUG level, the `openai`/`httpx` loggers record the gateway URL and payloads. Keep them at INFO or higher.

### Process notes

- The `pr`, `code-review`, `tdd` and `codebase-design` skills were not found on this VM. Their structure was applied by hand.
- `RESULT.json` `final_sha` is the commit with the final code and reports, immediately before the commit that adds `RESULT.json` itself.

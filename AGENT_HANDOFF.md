# AGENT_HANDOFF

Cross-subagent state file for the autonomous `openedx-ai-assistant` run.

## Workspace

- Checkout path: `/home/bench/src/openedx-ai-assistant`
- Branch: `deepseek/init-implementation`
- HEAD: `347587b0439c2102dda21ad1444bd49e8e1e2a81` (== BASE_SHA, no implementation yet)
- Remote: `git@github.com:epfl-cede/openedx-ai-assistant.git`
- Hostname: `staging-bench-deepseek`

## Reference pins

- BASE_SHA: `347587b0439c2102dda21ad1444bd49e8e1e2a81`
- EDX_PLATFORM_SHA: `83d5f8ad8406100c592860326a9b41d0d1ab5933` (branch `open-release/ulmo-sms.master`, clean)
- chatgpt-xblock SHA: `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82` (clean)
- Django pin (from `requirements/edx/base.txt` @ EDX_PLATFORM_SHA): `django==5.2.11`
- openai pin (same file): `openai==0.28.1`

## Slices

- Completed: none.
- Pending: TBD by Architecture and plan step.

## Fix rounds

- Round: 0 / 3

## Logs

- Detailed logs: none yet.

## Known limitations

- None recorded yet. Real-LMS integration is out of scope (manual post-deploy check only).

## Next action

Architecture and plan (PROMPT.md step 2): write `IMPLEMENTATION_PLAN.md` per SPEC section 7.

---

# Integration findings (file:line at EDX_PLATFORM_SHA unless noted)

## edx-platform baseline APIs (all at `83d5f8ad8406100c592860326a9b41d0d1ab5933`)

- Course-tab plugin entry point namespace + manager:
  - `openedx/core/lib/course_tabs.py:10` `COURSE_TAB_NAMESPACE = 'openedx.course_tab'`
  - `openedx/core/lib/course_tabs.py:13` `class CourseTabPluginManager(PluginManager)`; `get_tab_types()` at `:22`
  - `setup.py:65` `entry_points["openedx.course_tab"]` (registration examples `:66-:84`)
- `CourseTab` base: `xmodule/tabs.py:24` (class); `link_func` `:95`; `is_enabled(cls, course, user=None)` `:103`; `validate/load/from_json/to_json` in same class.
- `TabFragmentViewMixin`: `xmodule/tabs.py:246`; `fragment_view_name` `:250`; generic-tab `link_func` `:257`; `fragment_view` (import_string) `:279`; `render_to_fragment(request, course, **kwargs)` `:287`.
- `CourseTabList`: `xmodule/tabs.py:369`; `get_tab_by_type(tab_list, tab_type)` `:450`.
- `EnrolledTab`: `lms/djangoapps/courseware/tabs.py:21`; `is_enabled` `:26`:
  `user and user.is_authenticated and bool(CourseEnrollment.is_enrolled(user, course.id) or has_access(user, 'staff', course, course.id))`
- Dynamic tab list: `get_course_tab_list(user, course)` `lms/djangoapps/courseware/tabs.py:319`; `_get_dynamic_tabs(course, user)` `:354` (adds `is_dynamic` plugin tabs when `tab.is_enabled(course, user)`).
- Generic course-tab route: `lms/urls.py:741`
  `re_path(r'^courses/{COURSE_ID_PATTERN}/tab/(?P<tab_type>[^/]+)/$', CourseTabView.as_view(), name='course_tab_view')`
- `CourseTabView`: `lms/djangoapps/courseware/views/views.py:526`; `get()` uses `ensure_valid_course_key`, `data_sharing_consent_required`, `get_course_with_access(request.user, 'load', course_key)`, then `course.tabs + _get_dynamic_tabs(course, request.user)` and `CourseTabList.get_tab_by_type`.
- LMS `lms.djangoapp` AppConfig + `PluginURLs`:
  - `openedx/core/djangoapps/plugins/constants.py:ProjectType.LMS = 'lms.djangoapp'`; `SettingsType.COMMON = 'common'`
  - Example AppConfig `plugin_app`: `lms/djangoapps/discussion/apps.py:21-32` (`PluginURLs.CONFIG -> ProjectType.LMS -> NAMESPACE/REGEX/RELATIVE_PATH`).
  - Entry point list: `setup.py:140` `entry_points["lms.djangoapp"]` (e.g. `:141-:158`).
  - URL assembly: `lms/urls.py:999` `urlpatterns.extend(get_plugin_url_patterns(ProjectType.LMS))`.
  - App discovery: `lms/envs/common.py:3330-3333` `get_plugin_apps(ProjectType.LMS)` + `add_plugins`.
- Enrollment/access helpers:
  - `CourseEnrollment.is_enrolled(cls, user, course_key)`: `common/djangoapps/student/models/course_enrollment.py:898` (returns `is_active` bool).
  - `has_access(user, action, obj, course_key=None)`: `lms/djangoapps/courseware/access.py:126`.
- Modulestore / course lookup:
  - Abstract `modulestore.get_course(course_id, depth=0, **kwargs)`: `xmodule/modulestore/__init__.py:961`.
  - LMS wrapper `get_course(course_id, depth=0)` (raises `CourseRunNotFound` when None): `lms/djangoapps/courseware/courses.py:83`.
  - `get_course_with_access(user, action, course_key, depth=0, ...)`: `lms/djangoapps/courseware/courses.py:99`.
  - `get_course_overview_with_access(user, action, course_key, check_if_enrolled=False)`: `lms/djangoapps/courseware/courses.py:139`.
  - Modulestore accessor (as used by the reference): `xmodule.modulestore.django.modulestore`.
- `CourseOverview`: `openedx/core/djangoapps/content/course_overviews/models.py:45`; `get_from_id(cls, course_id)` `:397`.
- Course-key model field: `openedx/core/djangoapps/xmodule_django/models.py:67` `CourseKeyField` is a deprecated wrapper over `opaque_keys.edx.django.models.CourseKeyField`. Prefer the `opaque_keys.edx.django.models.CourseKeyField` directly (also used by `CourseOverview.id` at `.../course_overviews/models.py:75`).
- Static assets:
  - LMS staticfiles: `lms/envs/common.py:1226-1235` (`STATIC_ROOT`, `STATICFILES_DIRS`); `AppDirectoriesFinder` at `:1514`; `openedx.core.djangoapps.staticfiles.apps.EdxPlatformStaticFilesConfig` at `:2067`. Plugins ship `static/` under the package via `package_data` and rely on the standard `django.contrib.staticfiles` AppDirectoriesFinder.

## chatgpt-xblock reference behavior (all at `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82`)

- `chatgptxblock/ai_endpoint.py`:
  - `AI_SETTINGS_KEY = "ai_assistant"` `:19`; `PLACEHOLDER_API_KEY = "your-openai-api-key-here"` `:23`; `UNCONFIGURED_ERROR` `:28`.
  - `_clean` `:35`; `_clean_key` `:40` (placeholder => unset); `get_course_ai_settings` `:47`; `get_course_block` `:63` (via `xmodule.modulestore.django.modulestore`); `resolve_endpoint` `:79`.
  - Semantics to port: no public-OpenAI fallback; placeholder API key treated as empty and never sent; empty key is valid for network-authenticated gateways (client uses `"EMPTY"` sentinel).
- `chatgptxblock/chatgptxblock.py`:
  - Course-overview caps: `COURSE_OVERVIEW_MAX_CHARS=2500` `:18`, `COURSE_OVERVIEW_ABOUT_ITEM_CHARS=500` `:19`, `COURSE_OVERVIEW_MAX_CHAPTERS=30` `:20`, `COURSE_OVERVIEW_MAX_SUBSECTIONS=12` `:21`.
  - Helpers: `_clean_html` `:33`, `_fmt_date` `:43`, `_is_default_start` `:51` (2030-01-01 sentinel omitted), `_clean_name` `:71`.
  - Course overview construction (port to tab, public info only): `_about_line` `:260`, `_course_overview_heading` `:274`, `_course_dates` `:284`, `_course_structure` `:304`, `_collect_course_overview` `:335`, `_course_overview_cached` `:364`.
  - Unit-page context `_collect_course_context` `:180` is XBlock-only (walks parent chain) — NOT portable; the tab has no unit and SPEC forbids claiming "last unit viewed".
  - Provider client: `get_openai_client` `:457` (`OpenAI(api_key=api_key or "EMPTY", base_url=..., timeout=15.0, max_retries=0)`). NOTE: this plugin's timeout is 30s per SPEC section 4, not 15s.
  - Message build: `_build_messages` `:488` (system prompt, optional course overview as a second system message, then history, then pending question).
  - Moderation fail-open: `_get_answer` `:541`; moderation block `:556-:568` — `AuthenticationError` => explicit auth error; every other moderation exception => `pass` (fail open) when gateway disables `/moderations`.
  - Completion error mapping: `_get_answer` `:589-:626` (APITimeoutError, APIConnectionError, RateLimitError, AuthenticationError, generic; empty/`response.choices`/empty content guards `:628-:640`).
  - Persist only on success: `_get_answer` `:642-:643` (append user + assistant AFTER success; failure leaves history clean so question is repeatable).
  - History/reset handlers: `get_conversation` `:648`, `reset_conversation` `:656`.
- UI to mirror (`chatgptxblock/static/js/src/chatgptxblock.js`, `static/html/chatgptxblock.html`, `static/css/chatgptxblock.css`):
  - Empty state + user/assistant bubbles: JS `appendMessage`/`showEmptyState` (~`:33`, `:46`); assistant Markdown sanitized via `DOMPurify.sanitize(marked.parse(content))`; user text kept plain via `.text()`.
  - Enter to send / Shift+Enter newline: keydown handler (~`:174`); one request at a time (`awaitingAnswer` flag); loading bubble and error/restore-question behavior.
  - New-conversation reset with inline confirm + cancel (HTML toolbar/confirm `:8-:23`, JS `showConfirmBar` ~`:117`).
  - No viewport-height sizing (CSS header comment: never use `100vh`); fixed-height scrollable transcript; disabled-state styling for submit/new-conversation.

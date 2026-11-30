# Step 1 reconnaissance (read-only)

Baseline: `~/src/edx-platform` @ `83d5f8ad8406100c592860326a9b41d0d1ab5933` (branch `open-release/ulmo-sms.master`, clean).
Reference: `~/src/chatgpt-xblock` @ `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82` (branch `main`, clean).
All edx-platform pointers are `path:line` at that SHA (HEAD == SHA at recon time). Read with
`git -C ~/src/edx-platform show 83d5f8ad8406100c592860326a9b41d0d1ab5933:<path>`.

## Pins (`requirements/edx/base.txt`)

| package | pin | line |
|---|---|---|
| django | `django==5.2.11` | 173 |
| openai | `openai==0.28.1` (legacy; plugin needs `openai>=1,<3` -> the one documented conflict) | 820 |
| edx-django-utils | 8.0.1 | 452 |
| edx-opaque-keys[django] | 3.0.0 | 503 |
| web-fragments | 3.1.0 | 1250 |
| bleach[css] | 6.3.0 | 62 |
| markdown | 3.9 | 758 |
| nh3 | 0.3.1 | 795 |
| httpx[http2] | 0.28.1 | 663 |
| pydantic | 2.12.3 | 943 |
| requests | 2.32.5 | 1058 |

## Course tab plugin surface

- Entry-point namespace `openedx.course_tab`: `setup.py:65-85` (platform tabs, e.g. `discussion = lms.djangoapps.discussion.plugins:DiscussionTab`). Manager: `openedx/core/lib/course_tabs.py:10-19` (`COURSE_TAB_NAMESPACE`, `CourseTabPluginManager(PluginManager)`), `get_tab_types` sorts by `priority` then `type` (`:22-46`).
- `CourseTab` base: `xmodule/tabs.py:24`. Class attrs: `type` `:34`, `title` `:38`, `priority` `:56`, `is_dynamic` `:62`, `is_default` `:65`, `view_name` `:71`, `course_staff_only` `:74`. `__init__(self, tab_dict)` `:80-93`; `link_func` property `:95-101`; abstract `is_enabled(cls, course, user=None)` `:103-111`; `to_json` `:195`; `from_json` uses `CourseTabPluginManager.get_plugin` `:211-243`.
- `TabFragmentViewMixin`: `xmodule/tabs.py:246-293`. `fragment_view_name` `:250`; `__init__(self, tab_dict)` `:252`; `link_func` -> `reverse_func("course_tab_view", args=[str(course.id), self.type])` when `view_name` is falsy `:256-270`; `url_slug` = `"tab/" + type` `:272-277`; `fragment_view` = `import_string(fragment_view_name)()` `:279-286`; `render_to_fragment(self, request, course, **kwargs)` -> `fragment_view.render_to_fragment(request, course_id=str(course.id), **kwargs)` `:288-292`.
- `EnrolledTab`: `lms/djangoapps/courseware/tabs.py:21-28` — `is_enabled(cls, course, user=None)`: `user and user.is_authenticated and bool(CourseEnrollment.is_enrolled(user, course.id) or has_access(user, 'staff', course, course.id))`.
- Dynamic tabs: `_get_dynamic_tabs(course, user)` `lms/djangoapps/courseware/tabs.py:354-368` instantiates `tab_type({})` for every plugin with `is_dynamic` and keeps those whose `is_enabled` is true; sorted by name. `get_course_tab_list` `:319-351` appends them and sorts by priority (menu for legacy and MFE).
- Example fragment tab: `DiscussionTab(TabFragmentViewMixin, EnrolledTab)` `lms/djangoapps/discussion/plugins.py:21-53`; fragment view `DiscussionBoardFragmentView(EdxFragmentView).render_to_fragment(self, request, course_id=None, ...)` `lms/djangoapps/discussion/views.py:779-792`.
- Dynamic staff-only example: `InstructorDashboardTab` `lms/djangoapps/instructor/views/instructor_dashboard.py:72-90` (`is_dynamic = True`, priority 300).
- MFE menu: `course_home_api/course_metadata/views.py:134` uses `get_course_tab_list`; URL via `tab.link_func(course, reverse)` `course_home_api/course_metadata/serializers.py:27-29` -> our tab appears in the MFE menu with the legacy `course_tab_view` URL; no MFE change needed.

## Generic course-tab route

- URL: `lms/urls.py:735-743` `^courses/{COURSE_ID_PATTERN}/tab/(?P<tab_type>[^/]+)/$` -> `CourseTabView`, name `course_tab_view`.
- `CourseTabView(EdxFragmentView)` `lms/djangoapps/courseware/views/views.py:526-715`:
  - `get` decorated `ensure_csrf_cookie`, `ensure_valid_course_key`, `data_sharing_consent_required` `:530-533`.
  - `get_course_with_access(request.user, 'load', course_key)` `:539` (public courses can pass `load` for anonymous/unenrolled!).
  - `course_tabs = course.tabs + _get_dynamic_tabs(course, request.user)` `:542`; `get_tab_by_type` `:543`. A disabled dynamic tab yields `tab=None` -> `create_page_context` raises -> `handle_exceptions` `:630-659` renders 500 error page (re-raises when `settings.DEBUG`). **Persisted entries in `course.tabs` are NOT re-checked with `is_enabled`**, so the fragment view itself must enforce authorization + configuration (defence in depth; raise `Http404`/`PermissionDenied`, which `handle_exceptions` re-raises for `Http404`).
  - `create_page_context` `:661-698`; `render_to_fragment` -> `tab.render_to_fragment(request, course, **kwargs)` `:700-705`; standalone page `courseware/tab-view.html` `:707-715`.
- Template `lms/templates/courseware/tab-view.html`: inherits `main.html`, fragment `head_html()` in `head_extra`, `foot_html()` in `footer_extra`, `body_html()` in `content`.
- `EdxFragmentView` `openedx/core/djangoapps/plugin_api/views.py:19-130`: `vendor_js_dependencies`/`js_dependencies`/`css_dependencies` + `add_fragment_resource_urls(fragment)` `:67-80` (uses `staticfiles_storage.url`; vendor JS in head, JS in body). `render_to_fragment` is the abstract `web_fragments` `FragmentView` method.

## Plugin app registration

- Constants: `openedx/core/djangoapps/plugins/constants.py` — `ProjectType.LMS = 'lms.djangoapp'` `:21`, `SettingsType` `:25-37`; `PluginURLs`/`PluginSettings` re-exported from `edx_django_utils.plugins` `:6-11`.
- Example AppConfig `openedx/core/djangoapps/zendesk_proxy/apps.py:13-41` (`plugin_app = {PluginURLs.CONFIG: {ProjectType.LMS: {NAMESPACE, REGEX, RELATIVE_PATH}}, PluginSettings.CONFIG: {...}}`). Use the string `'lms.djangoapp'` (or `edx_django_utils.plugins` constants) — do not import `openedx.*`.
- LMS wiring: `INSTALLED_APPS.extend(get_plugin_apps(ProjectType.LMS))` `lms/envs/common.py:3330-3333`; `urlpatterns.extend(get_plugin_url_patterns(ProjectType.LMS))` `lms/urls.py:999`. In-repo `lms.djangoapp` entry points: `setup.py:140-158`.

## Authorization / enrollment / course access

- `has_access(user, action, obj, course_key=None)` `lms/djangoapps/courseware/access.py:126`; course actions incl. `'staff'` `:315-332`, `:438`.
- `CourseEnrollment` `common/djangoapps/student/models/course_enrollment.py:297`; `is_enrolled(cls, user, course_key)` `:897-910` (re-exported by `common/djangoapps/student/models/__init__.py:4`).
- Roles: `GlobalStaff` `common/djangoapps/student/roles.py:209`, `CourseRole` `:320`, `CourseStaffRole` `:348`, `CourseInstructorRole` `:365`. `has_access(..., 'staff', ...)` already covers staff/instructor/global staff; prefer it (EnrolledTab parity).
- Masquerade: `get_masquerade_role(user, course_key)` `lms/djangoapps/courseware/masquerade.py:256`.
- `get_course_with_access(user, action, course_key, depth=0, check_if_enrolled=False, ...)` `lms/djangoapps/courseware/courses.py:99-108`.

## Course data

- `modulestore()` `xmodule/modulestore/django.py:331`; `MixedModuleStore.get_course(self, course_key, depth=0, **kwargs)` `xmodule/modulestore/mixed.py:403`. Wrappers: `courseware.courses.get_course(course_id, depth=0)` `lms/djangoapps/courseware/courses.py:83-96` (raises `CourseRunNotFound`), `openedx.core.lib.courses.get_course_by_id(course_key, depth=0)` `openedx/core/lib/courses.py:95-109` (raises `Http404`). Reference uses `modulestore().get_course(course_key)`.
- `other_course_settings = Dict(scope=Scope.settings)` `xmodule/course_block.py:1055-1063`. Studio only shows it when `FEATURES['ENABLE_OTHER_COURSE_SETTINGS']` is true (`cms/djangoapps/models/settings/course_metadata.py:109-110`; default False `cms/envs/common.py:127`) -> README operator step.
- `CourseOverview(TimeStampedModel)` `openedx/core/djangoapps/content/course_overviews/models.py:45`; fields `display_name` `:76`, `display_number_with_default` `:77`, `display_org_with_default` `:78`, `start`/`end` `:80-81`, `enrollment_start/end` `:118-119`, `short_description` `:126`, `self_paced` `:129`; `get_from_id(cls, course_id)` `:397`.
- `DEFAULT_START_DATE = datetime(2030, 1, 1, tzinfo=utc)` `xmodule/course_metadata_utils.py:17` (reference imports the non-existent `xmodule.course_module`; port the sentinel as a package constant).
- About items: reference reads `course_key.make_usage_key("about", "short_description"|"instructor")` via modulestore `get_item`; `CourseOverview.short_description` is the supported public alternative. Platform helper `get_course_about_section(request, course, section_key)` `lms/djangoapps/courseware/courses.py:354`.

## Models / static / templates

- Course key field: `opaque_keys.edx.django.models.CourseKeyField` (edx-opaque-keys[django]==3.0.0), e.g. `lms/djangoapps/support/models.py:9,27`, `lms/djangoapps/courseware/models.py:30`. Platform wrapper `openedx/core/djangoapps/xmodule_django/models.py:67-74` is deprecated — do not use.
- Static: `STATICFILES_FINDERS` includes `AppDirectoriesFinder` `lms/envs/common.py:1511-1517` -> package `static/` is collected; reference by `staticfiles_storage.url(...)` (namespace under `openedx_ai_assistant/`).
- Templates: Django engine `APP_DIRS=False` but loaders include `MakoAppDirectoriesLoader` `lms/envs/common.py:860-886` (`common/djangoapps/edxmako/makoloader.py:107`), which loads app-directory templates; plain Django templates work unless first line is `## mako`.
- Legacy JS env: `base_vendor_js` loads `require.js` then `js/RequireJS-namespace-undefine.js` `lms/envs/common.py:1539-1557`, which sets `window.define/require/requirejs = undefined` (`lms/static/js/RequireJS-namespace-undefine.js`). `main.html:107-136` loads these before `head_extra`. Reference vendor `marked v12.0.2` / `DOMPurify 3.1.6` are UMD (`define.amd` branch): if a page exposes AMD `define` (SPEC 8 legacy smoke test) they would call anonymous `define()` -> RequireJS mismatch error and no globals. Plugin JS must not depend on UMD global detection (e.g. temporarily shadow `define`, or vendor non-UMD builds).
- CSRF: tab view sets the cookie (`ensure_csrf_cookie`); LMS jQuery adds `X-CSRFToken` from `csrftoken` (`common/static/js/src/lang_edx.js:47`). Plugin JS should send the header itself.

## chatgpt-xblock reference behaviour (`chatgptxblock/...`)

- `ai_endpoint.py`: `AI_SETTINGS_KEY = "ai_assistant"` `:19`; `PLACEHOLDER_API_KEY = "your-openai-api-key-here"` `:23`; strip + placeholder-as-empty `:36-45`; section read from `other_course_settings`, non-dict -> `{}` `:48-61`; `modulestore().get_course(course_key)` `:64-77`; `resolve_endpoint` -> `(base_url, api_key, error)`; no base_url -> error; empty key allowed `:80-106`. Do not copy/import.
- `chatgptxblock.py`:
  - limits `COURSE_OVERVIEW_MAX_CHARS=2500`, `ABOUT_ITEM_CHARS=500`, `MAX_CHAPTERS=30`, `MAX_SUBSECTIONS=12`, cache TTL 3600/60 `:17-28`.
  - `_clean_html` `:33-41`; `_fmt_date` `:43-48`; `_is_default_start` `:51-68`; `_clean_name` `:71-73`.
  - overview: heading `Course: <name> (<org> <code>, run <run>)` + `(self-paced)` `:274-282`; dates line `:284-302`; about lines `:260-272`; structure (chapters->subsections) `:304-333`; assembled + truncated `:335-362`; Django-cache wrapper `:364-391`.
  - client: `OpenAI(api_key=api_key or "EMPTY", base_url=..., timeout=15.0, max_retries=0)` `:457-486` (SPEC: 30 s).
  - messages: system `context_text`, extra system "General information about this course:\n" + overview, page context (N/A for tab), history, question `:488-525`. SPEC forbids claiming the current unit -> omit page context.
  - `_get_answer` `:541-645`: blank -> "Please enter a question."; moderation `client.moderations.create(input=question)`; flagged -> `{"answer": "Your question may contain disallowed content. Please revise your question."}` (not persisted); `AuthenticationError` -> auth error; **any other moderation exception -> fail open** `:557-569`. Completion `chat.completions.create(model, messages, max_tokens, temperature)` `:591-596`; maps `APITimeoutError`, `APIConnectionError`, `RateLimitError`, `AuthenticationError` `:597-621`; generic error leaks `str(e)` `:622-624` and outer handler leaks `type(e).__name__: e` `:523-539` (SPEC 10 forbids); empty `choices` / empty content -> error `:626-639`; persist user+assistant only on success `:641-643`. History cap: pops one item when >6 `:574-575` (SPEC: 50 stored / 20 sent).
  - `get_conversation` -> `{"messages": [...]}` `:647-653`; `reset_conversation` -> `{"status": "ok"}` `:655-664`.
  - disclaimer text `:401-410` (tab variant must not mention "current course page").
- UI: `static/html/chatgptxblock.html` (toolbar "+ New conversation", inline confirm "Start a new conversation? The current chat will be deleted." with Start/Cancel, `#chat-messages aria-live=polite`, textarea + Submit, `#error-message`); `static/js/src/chatgptxblock.js`: empty state "No messages yet. Ask your first question below." `:61-67`; assistant `DOMPurify.sanitize(marked.parse(...))`, user `.text()` `:42-58`; one request at a time + "Thinking..." bubble `:76-102`; restore question on error `:114-139`; Enter/Shift+Enter `:221-227`; confirm/cancel reset `:150-194`; history load on init `:194-214`. CSS: fixed 480px transcript `css:116-118`, textarea max-height 160px `css:227`.

## Decisions to settle in step 2 (record in IMPLEMENTATION_PLAN.md)

1. Moderation fail-open scope: reference fails open on every non-auth moderation exception; SPEC 2 says fail open only for a disabled `/moderations` endpoint and map every other failure to a stable safe error. Pick the exact SDK exception set treated as "disabled" (reference comment: gateway answers 403).
2. Safe error strings replace the reference's leaking messages; timeout wording must say 30 s (client JS timeout must exceed server timeout).
3. Course overview source: modulestore course block (reference) vs `CourseOverview`; no instructor-only content; cache or not.
4. Vendor Markdown/sanitizer strategy under legacy RequireJS (see above).
5. Fragment-level authorization + configuration check (tab enablement is not enforced by `CourseTabView` for persisted tab entries).

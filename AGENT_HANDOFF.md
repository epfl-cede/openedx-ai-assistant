# Agent handoff — open edx AI Assistant

## Repository state

| Repository | Checkout / HEAD | State |
| --- | --- | --- |
| `/home/bench/src/openedx-ai-assistant` | branch `glm/init-implementation` (from hostname `staging-bench-glm`), base/HEAD at branch creation `347587b0439c2102dda21ad1444bd49e8e1e2a81` (`master`) | Only this handoff added during reconnaissance; no worktree or clone |
| `/home/bench/src/edx-platform` | fixed `EDX_PLATFORM_SHA=83d5f8ad8406100c592860326a9b41d0d1ab5933`, branch `open-release/ulmo-sms.master` | Read-only inspection with `git show`/`git grep`; clean; no checkout or pull performed |
| `/home/bench/src/chatgpt-xblock` | `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82` (`main`) | Read-only inspection; clean |

Target remote: `git@github.com:epfl-cede/openedx-ai-assistant.git`. Default remote branch observed: `master`.

## Progress

- **Completed:** setup validation and reconnaissance (PROMPT steps 2.1–2.6); no inspectable baseline implementation existed beyond `README.md`, `SPEC.md`, and `PROMPT.md`.
- **Pending:** architecture/plan, implementation slices (slice 1 package/shell, slice 2 tabs/backend, slice 3 frontend/aggregation), adversarial review and required fixes, final QA, documentation/publication.
- **Fix round:** `0/3`.
- **Slice 1 findings:** implement marketing per current `SPEC.md` only. No pre-existing handoff or implementation decisions to preserve.

## Pinned integration findings

Paths and line numbers in the first subsections refer to the pinned `edx-platform` commit above; those in the final subsection refer to the pinned `chatgpt-xblock` commit.

### Packaging, tab, and routing APIs

- Exact requirement pins: `django==5.2.11` at `requirements/edx/base.txt:173`, `openai==0.28.1` at `requirements/edx/base.txt:820`. Treat these as exact versions, not ranges, as required by PROMPT 2.6.
- Tab discovery uses entry-point group `openedx.course_tab` and `PluginManager`: `openedx/core/lib/course_tabs.py:10-25`. Existing package registration is an `entry_points` dict in `setup.py:63-67`.
- A concrete tab normally combines `TabFragmentViewMixin` with `EnrolledTab`: `lms/djangoapps/discussion/plugins.py:14-30`. `EnrolledTab` gates on authenticated enrollment or staff access at `lms/djangoapps/courseware/tabs.py:21-34`; base tab/link behavior is at `xmodule/tabs.py:24-67,99-157`; fragment dispatch is at `xmodule/tabs.py:246-259`.
- Dynamic-tab GET rendering is `CourseTabView`: login/CSRF-cookie/cache decorators at `lms/djangoapps/courseware/views/views.py:526-533`; it repeats `get_course_with_access(..., check_if_enrolled=True)` at `:554-560`, obtains the registered tab at `:597`, and calls `render_to_fragment` at `:604`. The course access redirect is handled at `:561-567`.
- Dynamic route shape is `/courses/<course-id>/tab/<tab_type>/`, named `course_tab_view`, at `lms/urls.py:735-742`; rendering shell is `lms/templates/courseware/tab-view.html:1-34`.
- LMS plugin URL registration uses `PluginURLs` and `PluginSettings`: `lms/djangoapps/discussion/apps.py:21-26`. Platform plugin setup consumes `INSTALLED_APPS`, settings, and URL entry points at `lms/envs/common.py:3330-3333` (CMS analogue `cms/envs/common.py:1494-1498`).
- Default-tab assembly skips a generated type already present in `course.tabs`: `xmodule/tabs.py:411-421`. Persisted duplicate types therefore need explicit duplicate handling in the implementation plan/tests rather than an assumption.
- Per-course configuration is the course-scoped dictionary `other_course_settings`: `xmodule/course_block.py:1055-1063`. Only the fixed `ai_assistant` subkey is in scope.

### Course access, overview, and API mechanics

- `get_course()` loads by canonicalized key and verifies permission: `lms/djangoapps/courseware/courses.py:83-93`. `get_course_with_access()` and `check_if_enrolled` are the established course-view gate: `lms/djangoapps/courseware/courses.py:113-143`.
- Overview lookup/read is available via `CourseOverview.get_from_id`: `openedx/core/djangoapps/content/course_overviews/models.py:395-432`, or `get_course_overview_or_none`: `openedx/core/djangoapps/content/course_overviews/api.py:17-32`. Course display fields include `display_name` and `display_org_with_default`: `openedx/core/djangoapps/content/course_overviews/models.py:76-78`. Decide source consistency during architecture; `CourseBlock.other_course_settings` must remain configuration source.
- Existing fragment asset handling uses `staticfiles_storage.url` and `Fragment.add_css_url`/`add_javascript_url`: `openedx/core/djangoapps/plugin_api/views.py:73-80`. `CourseUpdatesFragmentView` demonstrates `render_to_string`, CSRF context, and a `Fragment`: `openedx/features/course_experience/views/course_updates.py:38-66`.
- Course-key URL conversion convention is `CourseKey.from_string`, then `get_course_with_access`: `openedx/features/course_bookmarks/views/course_bookmarks.py:30-44`. Method decorators are applied with `method_decorator` at `:30-33`.
- Model course keys commonly use `CourseKeyField(max_length=255, db_index=True)`: `common/djangoapps/course_action_state/models.py:13-16,65-69`. Enrollment filtering uses `CourseEnrollment.is_enrolled`: `common/djangoapps/student/models/course_enrollment.py:1135-1162`.

### Existing `chatgpt-xblock` behavior (read-only reference)

- Vendor-neutral adapter lives at `chatgptxblock/ai_endpoint.py`; it resolved course `other_course_settings["ai_assistant"]` at `:5-15`, normalized `base_url`/`api_key`/`model` at `:18-32`, and had no public OpenAI fallback. Placeholder `your-openai-api-key-here` is treated as unset at `:21-23,40-44`.
- Overview/version constants and cleanup: overview version `1`, max input `12000`, max question `800`, and default timeout `30` at `chatgptxblock/chatgptxblock.py:18-28`; stale wrapper removal at `:33-40`.
- Browser message validation used presence, numeric version, and max length: `chatgptxblock/static/js/src/chatgptxblock.js:14-31`.
- The reference is not installed into the target and remains untouched. No public OpenAI endpoint/key fallback may be copied.

## Artifacts and limitations

- Artifact: this `AGENT_HANDOFF.md` only; no implementation code, tests, build outputs, logs, or review report yet.
- No LMS process, dependency installation, migration, JavaScript build, or tests were run during reconnaissance. Host Python is 3.13.5; this is not evidence of a matching Open edX runtime.
- Reconnaissance verifies APIs in the pinned source, not behavior in a live Ulmo deployment. Staff interaction with `EnrolledTab` and duplicate persisted-tab behavior must be explicitly designed/tested against SPEC 2.2 rather than inherited blindly.
- Branch-local handoff commit and push are pending this file's creation. Reference SHAs remain fixed as listed above.

## Exact next action

Run **architecture/plan** (PROMPT 3.1 step 2): inspect `SPEC.md` for conflicts and produce `IMPLEMENTATION_PLAN.md` with concrete files/APIs, compatibility notes, persistent schema, message/aggregation algorithms, prompt/merkle formatting, security controls, bounded implementation slices, and unit/integration/negative/E2E test coverage. Include an architecture self-review and required fixes before any implementation code.

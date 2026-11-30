# Agent handoff — open edx AI Assistant

## Repository state

| Repository | Checkout / HEAD | State |
| --- | --- | --- |
| `/home/bench/src/openedx-ai-assistant` | branch `glm/init-implementation`, base `347587b0439c2102dda21ad1444bd49e8e1e2a81`; slice 2 parent `5abaaf00cc19a96ac25652864ae909a7f4ff56cb` | Slice 2 is contained in the commit at current `HEAD`; working tree clean before commit |
| `/home/bench/src/edx-platform` | fixed `EDX_PLATFORM_SHA=83d5f8ad8406100c592860326a9b41d0d1ab5933`, branch `open-release/ulmo-sms.master` | Read-only inspection with `git show`/`git grep`; clean; no checkout or pull performed |
| `/home/bench/src/chatgpt-xblock` | `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82` (`main`) | Read-only inspection; clean |

Target remote: `git@github.com:epfl-cede/openedx-ai-assistant.git`. Default remote branch observed: `master`.

## Progress

- **Completed:** setup, reconnaissance, architecture, slice 1 packaging/plugin discovery, and slice 2 Advanced Settings validation. `resolve_course_config` now returns immutable configured/incomplete/malformed results through the source-backed `lms.get_course_block` adapter; all defaults, type/range/URL checks, placeholder keys, ignored unknown keys, and redacted malformed-setting logs are covered. Slice 2 HEAD is the commit containing this handoff (parent `5abaaf00cc19a96ac25652864ae909a7f4ff56cb`).
- **Pending:** implementation slices 3–10 in the exact order below, full verification, adversarial reviews/fixes, final QA, documentation/publication.
- **Slice 1 tests:** RED `docker run --rm -v "$PWD:/workspace" -w /workspace python:3.11-slim sh -c 'python -m pip install pytest && python -m pytest -q tests/test_packaging.py::test_plugin_entry_points_and_independent_metadata'` → **1 failed** (`pyproject.toml` absent). GREEN `docker run --rm -v "$PWD:/workspace" -w /workspace python:3.11-slim sh -c 'python -m pip install -e ".[test]" && python -m pytest -q tests/test_packaging.py'` → **1 passed, 0 failed, 0 skipped**. Full commands/output: `artifacts/tdd/packaging-and-plugin-discovery.log`.

### Planned interfaces and seams

- `configuration.resolve_course_config(course_key)` returns explicit configured/incomplete/malformed results and owns all Advanced Settings validation.
- `lms.py` exclusively wraps `EnrolledTab`, `TabFragmentViewMixin`, `get_course_with_access`, modulestore `get_course`, `CourseOverview`, course-key fields, fragments/templates/static assets, and plugin URL constants at the pinned source pointers below.
- `conversations.get_history/ask/reset` owns bounded history/provider payload and reset generations; success appends a pair under a short row lock after the provider call, reset increments the generation, and no lock crosses the provider boundary.
- `providers.OpenAIProvider.moderate/complete` is the only SDK boundary; views are thin authorized course-scoped JSON adapters and the browser receives only same-course URLs and safe history.

### Ordered slices

1. Packaging and plugin discovery
2. Advanced-settings validation
3. Enabled native tab and safe fragment
4. Isolated persistent history and reset
5. Moderated successful multi-turn ask
6. Real OpenAI SDK guardrails and safe failures
7. Authorized course-scoped HTTP API
8. Legacy accessible browser conversation
9. Installation, dependency resolution, and operations
10. Full verification and release documents
- **Slice 2 tests:** initial RED using the public Python command in the log → **1 failed** (`configuration.py` absent); schema-matrix RED → **37 failed, 6 passed**; required-type SPEC regression RED → **6 failed, 39 passed**. Final GREEN `docker run --rm -v "$PWD:/workspace" -w /workspace python:3.11-slim sh -c 'python -m pip install -e ".[test]" && python -m pytest -q'` → **46 passed, 0 failed, 0 skipped** (45 configuration tests plus 1 packaging regression). Full output: `artifacts/tdd/advanced-settings-validation.log`.
- **Fix round:** `0/3`.
- **Slice 1 findings:** no XBlock dependency/import; installed entry points load the minimal app/tab classes.
- **Slice 2 findings:** SPEC section 3 controls wrong-type handling, so non-string required values are malformed while missing/blank required values remain incomplete; the conflicting plan sentence was corrected. Native tab inheritance/enablement/link/fragment behavior intentionally remains slice 3. Distribution build/install and dependency resolution remain slice 9.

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

- Artifacts: slice 1 RED/GREEN log at `artifacts/tdd/packaging-and-plugin-discovery.log`; slice 2 RED/GREEN log at `artifacts/tdd/advanced-settings-validation.log`; public Python image digest `sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34`.
- Only Docker Python 3.11 tests ran; no live LMS, migration, distribution build, browser, or real-provider checks ran. Both `codebase-design` and `tdd` skills (including `tests.md`/`mocking.md`) were unavailable; the plan and explicit red→green protocol were applied directly. Host tooling was not used as runtime evidence.
- Reconnaissance verifies APIs in the pinned source, not behavior in a live Ulmo deployment. Staff interaction with `EnrolledTab` and duplicate persisted-tab behavior must be explicitly designed/tested against SPEC 2.2 rather than inherited blindly.
- Slice 1 commit was pushed immediately; reference SHAs and clean statuses remain fixed as listed above.

## Exact next action

Start **slice 3: Enabled native tab and safe fragment** exactly as specified in `IMPLEMENTATION_PLAN.md`: create the red test `tests/test_tabs.py::test_enrolled_configured_learner_renders_one_ai_assistant_tab`, preserve its failure under `artifacts/tdd/`, implement only the assigned tab/fragment/public-overview adapters and template shell, then add anonymous/unenrolled/staff/config-disabled/link/duplicate/persisted-tab cases. Rerun the full public-Docker suite green, commit/push, and update this handoff. Do not implement persistence, conversations, providers, or HTTP endpoints before their assigned slices.

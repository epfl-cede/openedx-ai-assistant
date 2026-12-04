# Round-2 Spec review

**Report path:** `artifacts/review/spec-round-2.md`  
**Repository:** `/home/bench/src/openedx-ai-assistant`  
**Branch:** `glm/init-implementation`  
**BASE:** `347587b0439c2102dda21ad1444bd49e8e1e2a81`  
**Review HEAD:** `595c16f16c19a8bd13a120ff10bf8270c7c2d434`  
**Merge verdict:** **BLOCK**

## Review

### Correct

- **All round-1 acceptance fixes remain present.** The registered LMS route interpolates the course-ID capture (`openedx_ai_assistant/apps.py:12-17`), real `CourseAccessRedirect` denial is normalized to `PermissionDenied` (`lms.py:73-91`), staff-only chapters and subsections are excluded before public overview construction (`lms.py:114-136`), fixed-SHA source-signature tests exist (`tests/test_lms_signatures.py`), and the dependency test resolves the complete pinned `base.txt`, demonstrates the original OpenAI conflict, changes exactly that requirement, and resolves successfully (`tests/test_distribution.py:46-114`).
- **Authorization and isolation are correctly delegated to source-backed LMS seams.** Fragment, history, ask, and reset paths independently reauthorize; anonymous, unenrolled, public-course, cross-course, incomplete-configuration, malformed-configuration, CSRF, and staff/instructor cases have HTTP or fragment coverage (`fragments.py:12-17`; `views.py:32-71`; `tests/test_views.py`; `tests/test_tabs.py:229-257`). Persistence is keyed by user and canonical course key, with generation-based reset protection and short append transactions outside provider calls (`models.py:8-51`; `conversations.py:47-110,198-220`).
- **Section-4 limits match exactly:** 30-second timeout and zero retries (`providers.py:15,70-78`); stripped 1–4000-character questions (`conversations.py:13-19,159-164`); 16000-character stored replies (`conversations.py:94-99,177-186`); last-50 history and last-20 provider history (`conversations.py:29-36,49-60,166-172`); configured `max_tokens` in `1..4000` (`configuration.py:91-97`); 4000-character context text and 2500/30/12 overview bounds (`configuration.py:99-105`; `conversations.py:117-157`). Boundary, ordering, malicious-history, and no-persistence-on-failure tests cover these paths.
- **Provider behavior is appropriately bounded and safe.** Moderation precedes completion; empty/placeholder keys use `EMPTY`; only a moderation 403 fails open; authentication, timeout, connection, rate-limit, malformed-response, and unknown failures become stable learner-safe errors without raw provider details (`providers.py:25-54,57-131`). Public-context tests prove staff-only titles never enter provider messages.
- **The browser implementation uses the shipped template/assets and safe DOM construction.** It covers Enter/Shift+Enter, one-flight controls, recovery of questions, reset confirmation/cancellation, reload/history, accessible status regions, responsive layout, RequireJS load order, plain-text learner content, and sanitized assistant Markdown and URLs (`assistant.html`; `assistant.js`; `vendor/markdown.js`; `tests/browser/test_assistant.py`).
- **Independence and packaging checks are substantive.** Declared runtime dependencies are exactly `Django==5.2.11` and `openai>=1,<3` (`pyproject.toml:13-16`). No production/test import of `chatgptxblock`, `ai_endpoint.py`, XBlock runtime/usage-ID usage, or template/static XBlock reference was found. Wheel/sdist checks include migrations and browser assets, and fresh-install checks assert that `chatgptxblock` import fails. MIT licensing, `.gitignore`, installation, migration/rollback, configuration remediation, limits, security,OpenAI upgrade, and manual real-LMS limitations are documented.

### Finding — P0: the plugin is not a native dynamic tab, so normal LMS menu assembly omits AI Assistant

**Location:** `openedx_ai_assistant/tabs.py:6-15`; masked by `tests/test_tabs.py:82-89`.

**Controlling SPEC:**

> “Native dynamic course tab, exposed through Open edX's `openedx.course_tab` plugin entry point” (SPEC.md section 2, line 39).

> “A configured learner sees and renders the enabled tab” (SPEC.md section 9, line 238).

`AIAssistantTab` has the required entry point, title, type, priority, enrollment semantics, and fragment mixin, but never sets `is_dynamic = True`. It therefore inherits `CourseTab.is_dynamic = False` (`xmodule/tabs.py:61-65`). The pinned LMS collector explicitly includes only plugin classes satisfying:

```python
if getattr(tab_type, "is_dynamic", False):
```

(`lms/djangoapps/courseware/tabs.py:361-366`). The generic page similarly resolves its tab through `course.tabs + _get_dynamic_tabs(...)` (`lms/djangoapps/courseware/views/views.py:554-560`). Consequently, valid configuration does not make this plugin appear through the required dynamic-menu assembly or generic-tab lookup.

The green acceptance test manually executes `course.tabs.append(tab)` and then counts that manually persisted item. It therefore bypasses the collector and proves only instance/fragment behavior, not native dynamic discovery. The source-signature suite checks wrapped parameters but does not assert the collector’s dynamic-selection contract.

**Smallest fix:** set `is_dynamic = True` on `AIAssistantTab`; add a regression exercising the pinned dynamic/non-dynamic collector selection contract instead of manually persisting the tab. Re-run the canonical full matrix afterward.

## Fixed-point and verification evidence

The non-empty implementation history at this exact HEAD was recorded in the retained final re-review. Oldest first:

```text
67bd7b6 docs: record pinned integration reconnaissance
a3f0537 docs: define implementation architecture and TDD slices
5abaaf0 feat: register AI Assistant plugin
65d78e3 feat: validate course assistant settings
19bd561 feat: enable native assistant course tab
b10580c feat: isolate persistent assistant history
e670b15 feat: orchestrate moderated multi-turn asks
f367b6b feat: harden OpenAI provider failures
924ca77 feat: secure course-scoped assistant HTTP API
077efa3 feat: add accessible legacy assistant conversation
2718edf test: verify independent distribution installation
0c1ef1e test: record fresh full verification evidence
256bc4b fix: close review-round-1 LMS and verification gaps
ae175a7 docs: disposition review-round-1 findings
595c16f test: verify review-round-1 full matrix
```

Available tooling cannot materialize the committed `BASE...HEAD` patch; this was a current-tree review, not a claimed hunk-by-hunk diff inspection. The target has no working-tree changes against review HEAD `595c16f`.

The retained canonical run reports **165 passed, zero failed/skipped pytest tests**, plus **2 fresh-install smokes** (`artifacts/verification/review-round-1-matrix.log`). Those green tests do not invalidate this finding because they bypass native dynamic assembly. Tests were not rerun during this review; after correction, the supervisor must run **`make test`**.

Recorded references remain edx-platform `83d5f8ad8406100c592860326a9b41d0d1ab5933` and chatgpt-xblock `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82`, both previously reported clean. Independent current reference working-tree status was unavailable through the review tools; no reference files were changed. Real-LMS and real-provider checks remain unrun manual checks.

## Report/edit status

Available tools provide no file-writing capability, so `artifacts/review/spec-round-2.md` was not physically written. No code edits, commits, or pushes were performed.

**Final merge verdict: BLOCK** — the primary native dynamic-tab acceptance behavior is absent despite the otherwise comprehensive passing matrix.

# Fresh final Spec re-review — round 2

**Repository:** `/home/bench/src/openedx-ai-assistant`  
**Branch:** `glm/init-implementation`  
**BASE:** `347587b0439c2102dda21ad1444bd49e8e1e2a81`  
**Review HEAD:** `306e63cefb2c94d22648c24b3fdc4c486f976e14`  
**Verdict:** **PASS**

## Review

### Correct

- **Native dynamic-tab acceptance now follows the pinned LMS path.** `AIAssistantTab` declares `is_dynamic = True`, `allow_multiple = False`, title `AI Assistant`, type `ai_assistant`, priority `45`, and the fragment view (`openedx_ai_assistant/tabs.py:6-20`). `tests/test_lms_signatures.py:143-200` loads the installed `openedx.course_tab` entry point, executes the pinned `CourseTabPluginManager`, `_get_dynamic_tabs`, and `get_course_tab_list` definitions, and confirms:
  - exactly one assistant entry appears alongside the persisted courseware tab;
  - repeated menu assembly still produces exactly one;
  - `course.tabs` remains unchanged;
  - the link uses `course_tab_view/<course>/ai_assistant/`.
  
  Direct inspection confirms the pinned collector selects classes with `is_dynamic` (`/home/bench/src/edx-platform/lms/djangoapps/courseware/tabs.py:352-371`), while `CourseTabView.get` resolves `course.tabs + _get_dynamic_tabs(...)` (`/home/bench/src/edx-platform/lms/djangoapps/courseware/views/views.py:533-551`). `TabFragmentViewMixin` supplies the generic route when no `view_name` is set (`/home/bench/src/edx-platform/xmodule/tabs.py:246-265`).

- **All previously reported fixes remain present.** Real `COURSE_ID_PATTERN` registration, `CourseAccessRedirect` normalization, staff-only chapter/subsection exclusion, fixed-SHA adapter signature checks, full pinned-baseline dependency resolution, licensing, and ignore policy were independently inspected. The installed-menu regression now tests the behavior that previously exposed the dynamic-tab omission rather than manually persisting a tab.

- **Authorization, public-course behavior, and isolation satisfy the contract.** Fragment, history, ask, and reset paths independently authorize through the LMS adapter (`openedx_ai_assistant/fragments.py:10-30`; `views.py:32-78`). Anonymous and unenrolled users remain denied even when a course is publicly visible. Configuration, conversations, provider context, and generated endpoint URLs use the authorized course’s canonical key. Persistence is uniquely scoped by user and course; tests cover cross-user/cross-course isolation, staff/instructor access, malformed/incomplete configuration, CSRF, JSON validation, and unauthorized direct requests.

- **Persistence and reset behavior are bounded and race-safe.** No transaction remains open across moderation or completion. A generation snapshot prevents a pre-reset response from restoring cleared history; locked append/reset transactions and sequence allocation protect concurrent updates (`openedx_ai_assistant/conversations.py:38-110,159-220`). Questions are stripped and restricted to `1..4000` characters, replies to `16000`, stored history to 50 messages, and provider history to 20. Overview bounds are `2500/30/12`; context text is at most 4000 characters and configured `max_tokens` is `1..4000`.

- **Provider behavior is safe and specification-compliant.** The client uses a 30-second timeout, zero retries, configured URL/model/token values, and empty/placeholder-key handling. Moderation precedes completion; only moderation HTTP 403 fails open. Authentication, timeout, connection, rate-limit, malformed-response, and other failures map to stable redacted learner errors. Failed requests do not persist fabricated messages (`openedx_ai_assistant/providers.py:15-131`).

- **Browser security and accessibility remain intact.** Requests retain same-origin credentials and CSRF headers. Learner text uses text nodes; assistant Markdown is constructed through sanitizing DOM APIs without an unsafe HTML sink. Tests exercise keyboard behavior, one-flight controls, recoverable errors, reset confirmation/cancellation, reload/history, malicious HTML and URLs, accessible labels/live regions, responsive layout, and RequireJS load order.

- **Distribution and independence requirements are met.** Runtime dependencies are exactly `Django==5.2.11` and `openai>=1,<3`. No XBlock dependency, import, copied `ai_endpoint.py`, XBlock runtime, or usage-ID coupling was found. The full pinned `base.txt` resolution demonstrates the original `openai==0.28.1` conflict and successful resolution after changing only that pin. Wheel/sdist checks cover migrations, templates, JS/CSS/vendor assets, forbidden-source scans, and fresh installations where `chatgptxblock` is absent. Installation, migration, rollback, configuration remediation, security limits, OpenAI upgrade, and manual real-LMS limitations are documented.

### Fixed

- **Previous P0 native dynamic-tab omission:** resolved by `is_dynamic = True` and the installed-entry-point regression described above. The earlier route, authorization, confidential-context, signature-verification, resolver, license, and ignore-policy findings also remain resolved.

### Finding

**No issues found.** No unresolved Spec, security, or correctness omission qualifies at the required review HEAD.

### Verification and tooling limitations

- The checkout has no working-tree changes against review HEAD `306e63cefb2c94d22648c24b3fdc4c486f976e14`. Reflog records a non-empty target-branch history from the specified BASE through that HEAD, including the native dynamic-tab fix and subsequent verification commits.
- The retained canonical `make test` run at disposition HEAD `df4c16b98a07a31ba7cfe982c19aaa4ed082839a` exited 0 with **165 passed, 0 failed, 0 skipped**, plus **2/2 fresh-install smoke checks** (`artifacts/verification/review-round-2-matrix.json`). Tests were not rerun during this read-only review.
- Available tooling cannot materialize committed `BASE...HEAD` hunks. This was a direct current-tree audit against the pinned sources, not a claimed hunk-by-hunk committed-range review; consequently, exact path-level target-only attribution for every commit is unavailable. Current target and reference source showed no out-of-scope implementation coupling.
- Edx-platform remains pinned at `83d5f8ad8406100c592860326a9b41d0d1ab5933`; chatgpt-xblock at `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82`. They were inspected read-only. Independent current reference working-tree status was unavailable.
- The code-review skill and its word budget were unavailable. Real-LMS and real-provider checks remain explicitly documented manual post-deployment checks, not skipped automated requirements or claimed executions.
- No file-writing tool was available, so this report could not be physically appended to `artifacts/review/spec-round-2.md`. No code edits, commits, or pushes were performed.

- **Merge verdict: OK**
# Round-1 Spec review

**Report path:** `artifacts/review/spec-round-1.md`  
**Fixed point:** `BASE_SHA=347587b0439c2102dda21ad1444bd49e8e1e2a81`; reviewed `HEAD=0c1ef1e39c2cb83d80e70d248c10fcb585b36acf` on `glm/init-implementation`.

## Review

- **Correct:** The section-4 constants match the contract: 30-second timeout/zero retries, 1–4000-character questions, 16000-character stored replies, 50 stored messages, 20 provider-history messages, 2500/30/12 overview bounds, and configured `max_tokens` (`conversations.py:13-19`, `providers.py:15,77-78`). Tests exercise these boundaries, moderation ordering, persistence/reset races, user/course isolation, CSRF, JSON validation, stable provider errors, accessible controls, and XSS sanitization. `pyproject.toml` declares only matching Django and documented `openai>=1,<3`; production sources contain no XBlock reference, distribution checks reject copied `ai_endpoint.py`, and fresh-install checks prove `chatgptxblock` is absent. The target working tree is clean.

- **Finding — P1: real unenrolled-user denial is not translated into the safe HTTP response.**  
  **Location:** `openedx_ai_assistant/lms.py:76-85`; `openedx_ai_assistant/views.py:38-43`.  
  **Controlling SPEC:** “The generic course-tab URL and every chat HTTP endpoint enforce authorization server-side” (SPEC.md:46), and “Direct unauthorized page/chat/history/reset requests are rejected, even for public courses” (SPEC.md:240).  
  The JSON wrapper catches `PermissionDenied`, but the pinned LMS implementation raises `CourseAccessRedirect` for `EnrollmentRequiredAccessError` (`lms/djangoapps/courseware/courses.py:283-285`). That exception is neither caught by `_authorized` nor a `PermissionDenied`, so source-faithful unenrolled history/ask/reset requests can produce an unhandled error instead of the tested safe 403. Current HTTP tests replace the adapter with a fake that raises `PermissionDenied`, masking the discrepancy.  
  **Smallest fix:** Normalize LMS access exceptions to a package-neutral denial in the LMS adapter, map that denial to `access_denied`, and add a regression fake that raises the real enrollment-denial exception type.

- **Finding — P1: staff-only chapter/subsection names can enter the provider prompt.**  
  **Location:** `openedx_ai_assistant/lms.py:113-133`; consumed by `conversations.py:142-157,167-170`.  
  **Controlling SPEC:** “Public course information goes into the system prompt as context… Never include instructor-only course content or credentials” (SPEC.md:65).  
  `get_public_course_structure` walks every raw `course.get_children()` and `chapter.get_children()` result without checking `visible_to_staff_only`. The baseline explicitly defines that flag as “can be seen only by course staff” (`xmodule/modulestore/inheritance.py:57-60`); raw `get_children()` does not perform that visibility filtering. Consequently, a learner’s request can transmit staff-only titles to the external provider. Existing tests use only public synthetic structures.  
  **Smallest fix:** Exclude staff-only chapters and subsections before applying the overview caps, with tests proving hidden names never reach the provider.

- **Finding — P1: required source-signature verification is absent, despite completion evidence claiming it ran.**  
  **Location:** `tests/`; `TEST_RESULTS.md:77`; `artifacts/verification/final-matrix.json`, Python-suite coverage.  
  **Controlling SPEC:** “A **signature-verification test** parses the baseline source … and asserts that every wrapped symbol exists with the parameters the adapter calls. Fakes that drift from the source must fail CI” (SPEC.md:199).  
  There is no `tests/test_lms_signatures.py`, and no Python test references `EDX_PLATFORM_SHA`, parses the baseline adapter symbols, or invokes `git show`. Thus the advertised 149-test application suite does not contain this required check. The unenrolled-access mismatch above is a concrete example of fake/source drift escaping detection.  
  **Smallest fix:** Add the fixed-SHA source parser/signature suite for every wrapped LMS symbol and called parameter, and correct verification evidence only after it runs green.

- **Finding — P1: the resolver check does not resolve against `base.txt` as required.**  
  **Location:** `tests/test_distribution.py:63-104`.  
  **Controlling SPEC:** “A test resolves the plugin's declared dependencies against `base.txt` … and proves that `openai` is the only conflict” (SPEC.md:132).  
  The test reads `base.txt` only to assert two strings. Both pip commands instead resolve just `Django==5.2.11`, one OpenAI requirement, and the wheel. This demonstrates the intended direct OpenAI conflict, but cannot detect any other conflict with the full pinned environment.  
  **Smallest fix:** Run or equivalently report resolution using the complete pinned `base.txt`, preserving all requirements, and explicitly prove OpenAI is the sole required pin revision.

- **Finding — P2: required license decision and repository ignore policy are missing.**  
  **Location:** repository root; no `.gitignore`, license file, or README license decision found.  
  **Controlling SPEC:** “The repository has … a documented license decision, a `.gitignore`, and no committed caches, secrets, build artifacts, or environment state” (SPEC.md:274).  
  The implementation plan also promised these deliverables, but neither exists.  
  **Smallest fix:** Add the chosen license/decision consistently to documentation and packaging metadata, plus an appropriate `.gitignore`.

### Fixed-point and evidence limitations

Reflog confirms 12 commits after BASE, oldest first:

`67bd7b6` reconnaissance; `a3f0537` architecture; `5abaaf0` plugin registration; `65d78e3` settings validation; `19bd561` native tab; `b10580c` persistence; `e670b15` asks; `f367b6b` provider hardening; `924ca77` HTTP API; `077efa3` browser UI; `2718edf` distribution verification; `0c1ef1e` verification evidence.

The available review tool cannot inspect committed diffs, so I audited the current tree and supplied evidence rather than claiming an exact `BASE...HEAD` diff review. Reference branch SHAs match the handoff, which records both checkouts clean; independent reference working-tree status could not be rechecked. The `code-review` skill/word budget was unavailable in the accessible configured paths; no broad search was performed. No tests were rerun during review; after fixes, the supervisor must run a fresh canonical `make test`.

- **Merge verdict: BLOCK** — two behavioral/security issues and two mandatory verification omissions remain.

## Fresh final Spec re-review — round 1

# Fresh final Spec re-review — round-1 acceptance fixes

**Review HEAD:** `595c16f16c19a8bd13a120ff10bf8270c7c2d434`  
**BASE_SHA:** `347587b0439c2102dda21ad1444bd49e8e1e2a81`  
**Verdict:** **BLOCK**

## Review

- **Correct — all named round-1 acceptance fixes are verified in current source/tests:**
  - `apps.py` interpolates `lms.course_id_pattern()`, and `tests/test_packaging.py` matches a real course-scoped URL.
  - `lms.py:73-91` translates real LMS `CourseAccessRedirect` to `PermissionDenied`; `tests/test_lms_regressions.py` exercises that boundary.
  - `lms.py:114-136` excludes staff-only chapters and subsections; provider-payload coverage proves hidden titles are omitted.
  - `tests/test_lms_signatures.py` now parses fixed-SHA LMS source for the principal wrapped APIs.
  - `tests/test_distribution.py` resolves the complete pinned `base.txt`, demonstrates the original OpenAI conflict, changes exactly that pin, and successfully resolves the result.
  - Conversation/provider fixtures now execute the real configuration resolver while faking only `lms.get_course_block`.
  - MIT `LICENSE`, SPDX metadata, README license decision, and `.gitignore` are present.

  Authorization checks remain present on fragment/history/ask/reset paths, including authenticated enrollment-or-staff checks and public-course denial. Persistence is scoped by user and canonical course key. Section-4 limits match the specified constants. Production code contains no XBlock import, dependency, copied resolver, or `ai_endpoint.py`; declared runtime dependencies are only Django `5.2.11` and bounded OpenAI. Browser sanitization, CSRF, provider error mapping, distribution assets, and operator documentation were inspected without another concrete omission.

- **Finding — P0: the plugin is not a native dynamic tab, so normal LMS menu assembly omits AI Assistant.**  
  **Location:** `openedx_ai_assistant/tabs.py:6-15`; hidden by `tests/test_tabs.py:82-89`.  
  **Controlling SPEC:** “Native dynamic course tab, exposed through Open edX's `openedx.course_tab` plugin entry point” (SPEC.md:39), and “A configured learner sees and renders the enabled tab” (SPEC.md:238).  
  `AIAssistantTab` never sets `is_dynamic = True`. It therefore inherits `CourseTab.is_dynamic = False` (`xmodule/tabs.py:61-65`). The pinned LMS dynamic-tab collector explicitly skips such plugin classes:
  ```python
  if getattr(tab_type, "is_dynamic", False):
  ```
  (`lms/djangoapps/courseware/tabs.py:361-366`). Thus configuring a course does not make the native dynamic tab appear through the required path. The green test manually executes `course.tabs.append(tab)`, bypassing the collector and masking this behavior.  
  **Smallest fix:** set `is_dynamic = True` and add a regression that exercises the pinned collector’s actual dynamic/non-dynamic selection contract rather than manually persisting the tab. Re-run the canonical full matrix afterward.

- **Merge verdict: BLOCK.** The previously reported fixes are verified, but this newly identified omission prevents the primary native-tab acceptance behavior.

## Fixed-point and evidence

The checked-out branch ref resolves to the requested review HEAD and the working tree was clean. `.git/logs/HEAD` confirms non-empty `BASE..HEAD` history with these commits, oldest first:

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

The implementation files and subsequent commits confirm a non-empty range, but available tooling cannot materialize a committed `BASE...HEAD` patch; this was a current-tree review, not a claimed hunk-by-hunk diff inspection. Edx-platform and XBlock refs still resolve to their recorded SHAs and were accessed read-only. Independent reference working-tree status was unavailable.

The `code-review` skill and its word budget were not available in accessible paths. Tests were not rerun during this review; after the fix, the supervisor must rerun canonical `make test`.

## Report/commit/push status

**Requested report path:** `artifacts/review/spec-round-1.md`  
Available tools provide no append/write, Git commit, or push operation. Consequently this section was not physically appended, no commit SHA was created, and no push was attempted. The checkout remains clean at review HEAD `595c16f16c19a8bd13a120ff10bf8270c7c2d434`; no persistent push failure was observed or claimed.
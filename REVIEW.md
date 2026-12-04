# Review — final PASS after 2 fix rounds

## Fixed point and reports

- `BASE_SHA=347587b0439c2102dda21ad1444bd49e8e1e2a81`
- Reviewed HEAD: `0c1ef1e39c2cb83d80e70d248c10fcb585b36acf`
- Fix implementation HEAD: `256bc4b` (`fix: close review-round-1 LMS and verification gaps`); this aggregate/handoff is the following evidence commit.
- Original reports, retained verbatim: [Standards round 1](artifacts/review/standards-round-1.md) and [Spec round 1](artifacts/review/spec-round-1.md).

Commit list, oldest first:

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
<HEAD> docs: aggregate review-round-1 dispositions and handoff
```

## Disposition of every finding

| Finding | Disposition |
| --- | --- |
| Standards P0: registered LMS routes contain a literal `{COURSE_ID_PATTERN}` | **Fixed.** `lms.course_id_pattern()` lazily wraps the pinned `openedx.core.constants.COURSE_ID_PATTERN`; `apps.py` interpolates it. Packaging regression matches a real course-scoped history path and its `course_id` capture. |
| Standards/Spec P1: staff-only chapter/subsection names can be sent to the provider | **Fixed.** The public-structure adapter excludes `visible_to_staff_only` blocks before applying caps. Adapter and provider-payload regressions assert confidential titles never appear while public titles remain. |
| Standards/Spec P1: real `CourseAccessRedirect` enrollment denial is unhandled | **Fixed.** `lms.get_authorized_course` translates the pinned exception to Django `PermissionDenied` without exception chaining; the existing HTTP gate maps it to stable `access_denied` 403. A source-faithful fake raises `CourseAccessRedirect`. |
| Standards/Spec P1: signature verification absent despite source-verified claims | **Fixed.** `tests/test_lms_signatures.py` parses `git show $EDX_PLATFORM_SHA:path` and verifies every wrapped edx-platform symbol/called parameter used for tabs, fragment dispatch, access/enrollment, modulestore, overview, course-key fields, public visibility, and route capture. The public Docker commands install Git and mark the read-only mount safe without modifying it. |
| Standards/Spec P1/P2: dependency check omits complete pinned baseline | **Fixed.** The resolver obtains `base.txt` from the exact Git SHA, preserves all pinned requirements, proves the unmodified baseline plus wheel fails on OpenAI, replaces exactly one line with `openai>=1,<3`, and successfully resolves the complete set plus wheel. Public metadata-build prerequisites allow `mysqlclient` metadata generation. |
| Standards P1: tests fake package-owned configuration | **Fixed.** Conversation/provider fixtures now fake only `lms.get_course_block` with real Advanced Settings data and execute the real resolver; the disabled-overview case changes that settings data. |
| Standards/Spec P1/P2: license decision and `.gitignore` absent | **Fixed.** Added MIT `LICENSE`, SPDX packaging metadata/license file inclusion, README decision, and cache/build/environment ignore rules. |
| Judgment calls | **None reported; none waived.** |

## Regression evidence

Full command/output is retained in [`artifacts/tdd/review-round-1.log`](artifacts/tdd/review-round-1.log).

- **RED:** initial focused public-Docker run: **8 failed, 0 passed, 0 skipped**, independently covering licensing, real access translation, staff-only filtering, signature/source access, and fixed-revision baseline loading. The route assertion was blocked by the early licensing failure in the same test; subsequent runs exposed and corrected it rather than treating the collection as sufficient proof.
- Intermediate harness failures (missing Git/read-only-repository ownership and AST selector errors) were retained, not counted as green or hidden.
- **GREEN affected application/security/signature suite:** documented public `python:3.11-slim` command, **156 passed, 0 failed, 0 skipped**.
- **GREEN distribution/full-baseline resolution:** documented public `python:3.11-slim` command, **4 passed, 0 failed, 0 skipped**; the complete LMS baseline resolution passed after installing Git, `pkg-config`, and `libmariadb-dev` for metadata generation.
- No tests were skipped or weakened to obtain green. Limits, access/isolation, CSRF, provider safety, persistence, and sanitization suites remained in the 156-test run.

## Unresolved items and limitations

No round-1 finding remains unresolved. Fresh full canonical verification, including Chromium and fresh-container wheel/sdist smoke checks, was completed after round 1; round 2 requires another fresh run. Real-LMS and real-provider checks remain manual. The `code-review` and `tdd` skills were unavailable; explicit regression-first red/green TDD and an item-by-item report audit were applied instead.

---

## Fix round 2/3 — reviewed reports and fixed point

- Reviewed HEAD: `595c16f16c19a8bd13a120ff10bf8270c7c2d434`; implementation HEAD: `1c037135574f80048b489b31f78e35fd1b2af17f`.
- Reports retained verbatim: the original round-1 reports, the appended [fresh final Spec re-review — round 1](artifacts/review/spec-round-1.md), [Standards round 2](artifacts/review/standards-round-2.md), and [Spec round 2](artifacts/review/spec-round-2.md).
- `git diff 347587b0439c2102dda21ad1444bd49e8e1e2a81...595c16f` was non-empty. The reviewed range contains the 15 commits listed in the retained reports, from `67bd7b6` through `595c16f`; round-2 adds `1c03713`.
- Both reference checkouts were independently rechecked at their pinned SHAs with clean `git status --short`: edx-platform `83d5f8ad8406100c592860326a9b41d0d1ab5933`, chatgpt-xblock `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82`.

### Per-finding and per-note dispositions

| Report finding/note | Disposition and evidence |
| --- | --- |
| Fresh final round-1 Spec P0 and round-2 Spec P0: `AIAssistantTab` lacks `is_dynamic = True`, so the native collector omits it | **Fixed once for both duplicate reports.** `AIAssistantTab` now opts into the native dynamic collector. `test_installed_tab_uses_real_lms_dynamic_menu_assembly` loads the installed `openedx.course_tab` entry point through Python package metadata, executes the pinned `CourseTabPluginManager.get_tab_types`, `_get_dynamic_tabs`, and `get_course_tab_list` definitions, and proves the enabled `ai_assistant` instance appears exactly once beside a persisted native tab on every assembly, retains the generic `course_tab_view` link, and is never persisted into `course.tabs`. This runs the baseline LMS selection/menu code rather than a package-owned or hand-written collector seam. |
| Round-1 final/round-2 Spec: existing test manually appended a tab and masked discovery | **Fixed.** Removed the manual `course.tabs.append(tab)` acceptance setup and deleted the synthetic persisted-tab suppression test. Dynamic discovery now has a real source-executed LMS regression; no alternate duplicate assembly path was added to production. |
| Round-2 Spec: prior fixes remain correct (route, access normalization, public-context filtering, signatures, full-baseline resolution, authorization/isolation, limits, provider safety, browser safety, packaging/independence) | **Preserved and regression-tested.** The complete affected non-browser application/security/tab/package/signature suite remains green; no existing assertion was weakened. |
| Standards round 2: no finding; `OK with notes`; no Fowler maintainability problem | **No code action required.** The report contains no hard violation or judgment call to waive. Its positive correctness, cohesion, security, packaging, and round-1-fix observations were checked against the preserved code; only the one-line native dynamic attribute and focused tests changed. |
| Standards round 2: review used current-tree inspection and did not rerun tests; prior 165-test evidence was code-identical to `ae175a7` | **Dispositioned with fresh regression-first evidence.** This round's tests were actually run in public Docker; the old matrix is historical only and is not represented as post-fix full verification. |
| Standards round 2: round-1 route/access/public-context/signature/fake-boundary/license fixes verified | **Preserved.** All associated tests remained in and passed the affected 156-test suite. |
| Standards round 2: reference status/manual limitations and zero reviewer edits | **Confirmed where observable.** References are clean and unchanged. Read-only reviewers could not write reports, so their complete retained outputs were copied into the repository before triage. Real-LMS and real-provider execution remain unrun manual checks. |
| Both Spec reports: reviewer report paths were not physically written because reviewers lacked write/commit/push tools | **Resolved by the writer.** The complete reports are now committed, including the appended final round-1 re-review. This disposition has no runtime-code effect. |

### Round-2 RED/GREEN evidence

Full command/output is retained in [`artifacts/tdd/review-round-2.log`](artifacts/tdd/review-round-2.log).

- **Harness setup RED:** the first source-execution attempt failed with missing `COURSE_TAB_NAMESPACE`; this was not accepted as product RED. The source namespace was completed without changing implementation.
- **Actual product RED:** focused public-Docker command failed **1 test** with the native menu `['courseware']` instead of `['courseware', 'ai_assistant']`, directly reproducing the review finding.
- **Focused GREEN:** native dynamic assembly plus public tab/package regressions: **15 passed, 0 failed, 0 skipped**.
- **Affected application/security/tab/package/signature GREEN:** documented `python:3.11-slim` command: **156 passed, 0 failed, 0 skipped**.
- No tests were skipped, dependency-faked at a package boundary, or replaced with a manual menu-append shortcut. Distribution/full-baseline resolution and Chromium are unchanged by this fix but must be included in the next **FRESH FULL** verification before the round can be called fully verified.

### Remaining action and limitations

No substantive finding or standards note remains unresolved in this fix round. The fresh full canonical verification and fresh final Spec re-review are now complete and recorded below. Real-LMS plugin discovery/menu rendering and real-provider calls still have not been run; source-executed pinned LMS functions plus external-API fakes are not a live LMS deployment test.

---

## Fresh final Spec re-review — round 2: PASS

- Fixed BASE remains `347587b0439c2102dda21ad1444bd49e8e1e2a81`; final review HEAD is `306e63cefb2c94d22648c24b3fdc4c486f976e14`.
- The complete reviewer output is appended verbatim to [`artifacts/review/spec-round-2.md`](artifacts/review/spec-round-2.md) as **“Fresh final Spec re-review — round 2”**. Verdict: **PASS / no issues found / merge OK**.
- All round-1 and round-2 Standards/Spec findings and notes are dispositioned above. The duplicate native dynamic-tab findings were fixed once, all earlier fixes are preserved, no judgment call was waived, and there are **no unresolved findings**.
- Fresh final full-suite evidence after the last production-code change: `make test` exit 0 with **165 passed, 0 failed, 0 skipped**, plus **2/2 wheel/sdist fresh-container install smokes**. See `TEST_RESULTS.md` and `artifacts/verification/review-round-2-matrix.{json,log}`.
- Reviewer tooling limitations are retained verbatim: no reviewer tests were rerun; the fresh final review used current-tree inspection rather than claiming committed-hunk access; independent reference status was unavailable to that reviewer. Delivery independently rechecked both pinned references clean and unchanged.
- `code-review` and `tdd` skills were unavailable in accessible paths; explicit Fowler/spec audits and regression-first red/green evidence were used instead.

## Final commit inventory

All commits from fixed BASE through verified HEAD `306e63c`, oldest first:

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
1c03713 fix: register assistant through native dynamic tabs
df4c16b docs: disposition review-round-2 native tab findings
306e63c test: verify review-round-2 full matrix
<this commit> docs: finalize delivery artifacts
```

The final entry is the metadata-only delivery commit containing this inventory; its actual SHA is available from Git and reported separately because embedding it here would be self-referential. The verified implementation SHA in `RESULT.json.final_sha` remains `306e63cefb2c94d22648c24b3fdc4c486f976e14`.

## Final outcome

**PASS — fix rounds used: 2 of 3. No unresolved Spec, Standards, correctness, authorization/isolation, secret-leak, reference-boundary, or skipped-as-proof findings.** Real-LMS and real-provider checks remain explicitly unrun manual post-deploy limitations.

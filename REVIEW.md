# Review — fix round 1/3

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

No review finding remains unresolved. Fresh full canonical verification, including Chromium and fresh-container wheel/sdist smoke checks, is the next action and has not been claimed in this fix-round report. Real-LMS and real-provider checks remain manual. The `code-review` and `tdd` skills were unavailable; explicit regression-first red/green TDD and an item-by-item report audit were applied instead.

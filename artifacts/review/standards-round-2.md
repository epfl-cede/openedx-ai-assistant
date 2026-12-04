# Standards review — round 2

**Fixed point:** `347587b0439c2102dda21ad1444bd49e8e1e2a81`  
**Review HEAD:** `595c16f16c19a8bd13a120ff10bf8270c7c2d434` on `glm/init-implementation`  
**Merge verdict:** **OK with notes**

## Review

### Scope and method

- Audited the current HEAD implementation, browser assets, tests, packaging, migration, documentation, round-1 dispositions, and fresh verification evidence. The working tree has no changes against review HEAD.
- Available tooling cannot produce committed `BASE...HEAD` hunks, so this is a current-tree review of the changed seams—not a claimed hunk-by-hunk committed-range inspection.
- The `code-review` skill was unavailable. An equivalent explicit review applied the full Fowler baseline: duplication, long/complex units, coupling and feature envy, data clumps, inappropriate inheritance, dead code, speculative generality, naming, and module cohesion. Tooling-enforced style was excluded.
- No tests were rerun in this read-only review. Existing fresh evidence records `make test` exit 0: **165 passed, 0 failed, 0 skipped**, plus **2/2 fresh-install smokes**, at code-identical `ae175a7`; `595c16f` records that verification (`artifacts/verification/review-round-1-matrix.json`).

### Correct

- Authorization is independently enforced for HTTP and fragments (`views.py:32-46`, `fragments.py:12-17`). Canonical course keys scope configuration, persistence, overview, and endpoint URLs. Tests exercise anonymous, unenrolled, public-course, staff/instructor, cross-user, and cross-course behavior.
- History and provider payloads are server-derived and bounded correctly: question `1..4000`, stored replies `16000`, history `50`, provider history `20`, overview `2500/30/12` (`conversations.py:13-19,84-127,131-170`). Reset generations and short row-lock transactions prevent late-response restoration without holding locks across provider calls.
- Provider configuration uses timeout 30, zero retries, configured tokens, moderation-first ordering, fail-open only for moderation 403, and stable redacted failures (`providers.py:15,66-122`).
- Browser output uses text nodes and DOM construction, with protocol filtering and safe templating; no unsafe HTML sink or CSRF exemption was found. Credential-looking repository strings are synthetic fixtures or illustrative documentation examples.
- Production sources contain no XBlock import or copied resolver; runtime dependencies remain exactly `Django==5.2.11` and `openai>=1,<3`. The distribution test resolves the complete pinned `base.txt` and checks the one-line OpenAI exception (`tests/test_distribution.py:62-136`).
- Modules remain cohesive and appropriately small; no concrete Fowler-smell or maintainability issue warrants a change.

### Fixed — round-1 dispositions verified

- **Route capture:** real `COURSE_ID_PATTERN` is interpolated (`apps.py:10-17`, `lms.py:7-14`), with an actual course-URL capture regression (`tests/test_packaging.py:61-68`).
- **Access normalization:** `CourseAccessRedirect` becomes chained-free `PermissionDenied` (`lms.py:85-101`), with a source-faithful regression (`tests/test_lms_regressions.py:12-42`).
- **Instructor-only context:** staff-only chapters/subsections are excluded (`lms.py:119-149`) and provider-payload tests prove confidential titles are absent (`tests/test_conversations.py:364-399`).
- **Source verification:** fixed-SHA AST checks now cover wrapped LMS interfaces and route/public-visibility contracts (`tests/test_lms_signatures.py`).
- **Approved fakes:** conversation/provider fixtures fake LMS course blocks while retaining the real configuration resolver (`tests/test_conversations.py:36-54`, `tests/test_providers.py:330-344`).
- **Repository policy:** `LICENSE`, `.gitignore`, and matching packaging metadata are present.

### Finding

**No issues found.** No unresolved hard violation or judgment-call finding qualifies.

### Boundaries and notes

- edx-platform remains at `83d5f8ad8406100c592860326a9b41d0d1ab5933` on `open-release/ulmo-sms.master`; chatgpt-xblock remains at `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82` on `main`. Reflogs show no subsequent mutation, and prior verification records both clean. Independent reference working-tree status is unavailable through the supplied tools; this review made no reference changes.
- Real-LMS and real-provider checks remain explicitly unrun manual deployment checks, not hidden failures.
- Commit list: `67bd7b6`, `a3f0537`, `5abaaf0`, `65d78e3`, `19bd561`, `b10580c`, `e670b15`, `f367b6b`, `924ca77`, `077efa3`, `2718edf`, `0c1ef1e`, `256bc4b`, `ae175a7`, `595c16f`.
- **Zero edits, commits, and pushes performed.**
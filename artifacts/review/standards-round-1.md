# Standards review — round 1

**Report path:** `artifacts/review/standards-round-1.md`  
**Fixed point:** `347587b0439c2102dda21ad1444bd49e8e1e2a81`  
**Review HEAD:** `0c1ef1e39c2cb83d80e70d248c10fcb585b36acf`  
**Merge verdict: BLOCK**

## Scope and provenance

The non-empty implementation history is confirmed by the repository reflog and `TEST_RESULTS.md`. Available tooling cannot produce a committed `BASE...HEAD` diff, so this is a rigorous review of the affected HEAD files, not a claimed hunk-by-hunk committed-range inspection. The target working tree has no changes against review HEAD.

Commits, oldest first:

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
```

Standards applied: `SPEC.md` sections 2–10, `IMPLEMENTATION_PLAN.md` adapter/test-seam contracts, Open edX plugin and course-tab conventions, and the reference moderation/overview behavior. The `code-review` skill and its Fowler checklist/word budget were unavailable in the expected harness locations; an equivalent review covered Fowler’s duplication, size, coupling, abstraction, data, inheritance, speculative-generality, and naming smells. Tooling-enforced style issues were skipped.

## Hard violations

### P0 — Registered LMS chat routes contain an uninterpolated placeholder

- **Location:** `openedx_ai_assistant/apps.py:12-17`, especially line 15.
- **Evidence:** The registered regex is literally `r"^courses/{COURSE_ID_PATTERN}/ai-assistant/"`. Unlike Open edX’s `DiscussionConfig`, it neither imports/interpolates `COURSE_ID_PATTERN` nor formats the string. Real course URLs therefore do not match the package routes. `tests/test_packaging.py:61-68` repeats the broken literal, while `tests/urls.py:7-10` installs an unrelated handwritten route, allowing all HTTP tests to pass without exercising plugin registration.
- **Smallest fix:** Resolve the pinned platform constant through the promised `lms.py` adapter, preserving lightweight installation imports, and test the registered regex against a real course-scoped history/ask/reset URL.

### P1 — Staff-only course-structure names can be sent to the provider

- **Location:** `openedx_ai_assistant/lms.py:113-134`.
- **Evidence:** Raw modulestore children and grandchildren are traversed solely for `display_name`; neither chapters nor subsections are checked for `visible_to_staff_only`. The platform defines that field as visible only to course staff. These names enter `_course_overview` and then provider messages. The mocked structure in `tests/test_conversations.py:429-467` cannot expose this omission.
- **Standard:** SPEC section 2: “Never include instructor-only course content.”
- **Smallest fix:** Exclude staff-only blocks from public structure and add a provider-payload regression containing staff-only chapter/subsection names.

### P1 — Required source-signature verification is absent, despite green claims

- **Location:** `openedx_ai_assistant/lms.py:42-141`; no `tests/test_lms_signatures.py` or equivalent test exists.
- **Evidence:** Searching tests for `EDX_PLATFORM_SHA` and signature verification finds only the distribution requirements check. No test parses pinned source or verifies wrapped symbols/parameters. Nevertheless, `TEST_RESULTS.md:77` and `artifacts/verification/final-matrix.json:76` claim source-verified adapters.
- **Standard:** SPEC section 8 adapter/signature contract.
- **Smallest fix:** Add signature tests over `git show ${EDX_PLATFORM_SHA}:<path>` for every adapter call, and correct the evidence until those tests pass.

### P1 — Dependency check does not resolve against the platform baseline

- **Location:** `tests/test_distribution.py:63-115`; `scripts/test.sh:6,16` and `scripts/test-distribution.sh:6,16`.
- **Evidence:** pip receives only `Django`, `openai`, and the wheel—not the full `requirements/edx/base.txt`. Thus transitive conflicts with the LMS environment can pass unnoticed. The tests read the mounted checkout’s current `base.txt`; the exported `EDX_PLATFORM_SHA` is never consumed, so moving the reference HEAD changes the claimed fixed-point result.
- **Standard:** SPEC sections 5, 8, and 9.
- **Smallest fix:** Resolve against pinned-SHA baseline content, demonstrate the original failure, replace only the OpenAI pin, and successfully resolve the complete resulting requirements set.

### P1 — Tests fake a package-owned application module

- **Location:** `tests/test_conversations.py:37-54` and `tests/test_providers.py:331-340`.
- **Evidence:** Both fixtures replace `configuration.resolve_course_config`, bypassing the package’s real configuration application boundary rather than faking only LMS/provider seams.
- **Standard:** SPEC section 8: “Fake only external AI/HTTP boundaries and the `lms.py` adapters, never this package’s own application modules.”
- **Smallest fix:** Fake `lms.get_course_block` with validated `other_course_settings` and leave the real resolver active.

### P1 — Required repository license decision and `.gitignore` are missing

- **Location:** Repository root; neither `LICENSE*` nor `.gitignore` exists. `pyproject.toml` also records no license decision.
- **Standard:** SPEC section 10 and `IMPLEMENTATION_PLAN.md:147`.
- **Smallest fix:** Add the chosen project license/notice and a `.gitignore` covering caches, builds, environments, and local state.

## Correct

- Course authorization/configuration is independently applied to HTTP routes (`views.py:32-46`) and fragment rendering (`fragments.py:12-17`).
- Persistence is scoped by user/course, with generation-based reset and short append transactions; provider calls occur outside transactions.
- Question/history/reply bounds and moderation-before-completion order are implemented.
- Provider errors discard raw exception/provider details; browser rendering uses text nodes rather than HTML parsing.
- No production XBlock import, CSRF exemption, real credential, or unsafe HTML-rendering sink was found. Credential-looking strings are documented/test fixtures.

## Judgment calls

None beyond the hard findings above.

## Verification and boundaries

Tests were not rerun in this review. After fixes, the supervisor must run the fresh canonical **`make test`** matrix and add focused regressions for each correction.

Both reference branch refs still match the recorded SHAs:

- edx-platform `83d5f8ad8406100c592860326a9b41d0d1ab5933`, branch `open-release/ulmo-sms.master`
- chatgpt-xblock `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82`, branch `main`

Current clean-status commands were unavailable; prior verification records both clean. No reference files, code, handoff, or review evidence were modified. **Zero commits and zero pushes performed.**
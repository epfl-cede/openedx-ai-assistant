# REVIEW

- Fixed point: BASE_SHA `347587b0439c2102dda21ad1444bd49e8e1e2a81`; branch `claude/init-implementation`.
- Reference checkouts unchanged and clean: edx-platform `83d5f8ad8406100c592860326a9b41d0d1ab5933`, chatgpt-xblock `35c8aeb45c229c2c10c06c42cb1c9afabe18aa82`.
- `code-review` skill not found on this VM; reviews applied the Fowler baseline and SPEC.md by hand.
- Outcome: **both gates PASS in round 2**; fix rounds used: 1 of 3; unresolved findings: none. Final code commit `67bef51`; whole suite reran green on it in a fresh verification (`1e99f1f`, see `TEST_RESULTS.md`).

## Summary per round

| round | reviewed HEAD | standards (`artifacts/review/standards-round-<n>.md`) | spec (`artifacts/review/spec-round-<n>.md`) | fix |
|---|---|---|---|---|
| 1 | `880df13` | GATE: FAIL. REQUIRED-FIX ST-1 (major), ST-2; JUDGMENT ST-3..ST-12 | GATE: FAIL. REQUIRED-FIX S1 (major), S2; JUDGMENT S3..S5 | step 6 fix round 1 -> `67bef51`; step-4 verification GREEN on `c355be0` (`1e99f1f`) |
| 2 | `1e99f1f` | GATE: PASS. All round-1 items resolved or justification accepted; no new findings | GATE: PASS. S1-S4 resolved, S5 justification accepted; no new findings (this was also the step-7 fresh spec re-review, since round 1 changed acceptance behaviour) | none needed |

Process note: fix round 1 (step 6) was interrupted once by an API rate limit and resumed by a fresh subagent from the committed/handoff state; the resumed run produced `67bef51` and the red/green logs `artifacts/tdd/review-round-1-*.log`.

## Commits `git log 347587b..1e99f1f --oneline` (reviewed in round 2)

```
1e99f1f Step 4 verification (round 1) on c355be0: GREEN
c355be0 Handoff: review fix round 1 pushed (67bef51)
67bef51 Review round 1 fixes (S1 S2 S3 S4 ST-1 ST-2 ST-4/7/9/11)
87e518f Review round 1: standards and spec reports
880df13 Step 4 verification (initial) on 99bb48e: GREEN
99bb48e Handoff: slice 18 pushed (9a966d4)
9a966d4 Slice 18 operator-docs
7d205a6 Handoff: slice 17 pushed (8598f2c)
8598f2c Slice 17 dist-install-independence
aeeacd0 Handoff: slice 16 pushed (bf4839a)
bf4839a Slice 16 browser-reset-sanitize-legacy
e6cc260 Slice 15 browser-chat-ui
04bc4f2 Slice 14 tab-fragment-page
dfcd2a5 Slice 13 assistant-markdown-rendering
618469d Slice 12 reset-isolation-concurrency
6008797 Slice 11 course-overview-context
40bcf56 Handoff: slice 10 push workaround
99501ba Slice 10 history-and-payload-bounds
19e48e5 Slice 9 provider-failures-moderation
c56b569 Slice 8 provider-client-config
958ec13 Slice 7 ask-persists-history
d3526ad Slice 6 history-endpoint-access
a3fe7c0 Slice 5 tab-enablement
131f356 Handoff: record slice 4 push
7bc9047 Slice 4 lms-adapters-signature
92f47f2 Slice 3 configuration-validation
a6f23c1 Slice 2 dependency-resolution
7d041d1 Slice 1 packaging-registration
2ac1a0a Add step-2 implementation plan and update handoff
734699d Record git identity note and push status in handoff
c6a07ee Add step-1 reconnaissance handoff and recon notes
```

Subjects shortened. After this list come only the step-8 delivery commits (round-2 reports, `REVIEW.md`, `TEST_RESULTS.md`, `PR_BODY.md`, then `RESULT.json`); they change no code.

## Round 1

- Reviewed HEAD `880df13`. Reports: `artifacts/review/standards-round-1.md` (GATE: FAIL — REQUIRED-FIX ST-1, ST-2; judgment calls ST-3..ST-12 without justification), `artifacts/review/spec-round-1.md` (GATE: FAIL — REQUIRED-FIX S1, S2; judgment calls S3..S5). Commit list `BASE_SHA..880df13`: see either report.
- Spec reviewer's explicit checks passed: changes in this repo only; no chatgpt-xblock dependency/import/vendored resolver; SPEC section 4 limits exact with boundary tests; `openai` the only declared conflict; no authorization, isolation or secret-leak gap found against the tests.

## Round 1 dispositions

| id | sev | class | disposition | change / justification | regression test | evidence |
|---|---|---|---|---|---|---|
| S1 | major | REQUIRED-FIX | fixed | Removed `maxlength` from the question `<textarea>`; the whole question is sent and the server's `question_too_long` (400) message is shown with the question restored. Server is the single length rule (strip, then 1..4000 code points). | `tests/dom/test_chat_ui.py::test_oversized_question_is_sent_whole_and_kept_when_the_server_rejects_it`; `tests/test_tab_fragment.py::test_question_field_and_buttons_are_labelled` now asserts no `maxlength` | `review-round-1-question-not-truncated.log` |
| S2 | minor | REQUIRED-FIX | fixed | `question_too_long` message: "Your question is too long. Please use at most 4000 characters." | `tests/test_http_ask.py::test_question_too_long_message_states_the_inclusive_4000_character_limit` | `review-round-1-question-too-long-message.log` |
| S3 | minor | JUDGMENT | fixed | Overview structure also skips chapters/subsections whose `start` is in the future and those with a nonempty `group_access` (content group/cohort), with their children; the overview is cached per course, so only what every learner sees is used. Fake `FakeBlock` gains the baseline `InheritanceMixin` fields `start`/`group_access` (signature-checked). README overview wording corrected. | `tests/test_course_overview_context.py::test_unreleased_and_group_restricted_blocks_stay_out_of_the_prompt`; `tests/test_lms_signatures.py::test_fake_block_fields_read_by_the_overview_are_baseline_fields`; `tests/test_readme.py::test_overview_description_names_every_kind_of_skipped_block` | `review-round-1-overview-unreleased-restricted.log`, `review-round-1-readme-retirement-overview.log` |
| S4 | minor | JUDGMENT | fixed (test added) | Migration round trip `zero` -> forward is now tested (README rollback). Red shown by mutation (irreversible `RunPython`). | `tests/test_migrations.py::test_migrations_roll_back_to_zero_and_forward_again` | `review-round-1-migration-rollback.log` |
| S5 | minor | JUDGMENT | kept, justified | SPEC §2: "When a gateway has disabled its `/moderations` endpoint, fail open … Every other failure becomes a stable learner-safe error." The reference (`chatgptxblock.py:556-569`) fails open on any non-auth exception, which would also skip moderation on timeouts, 429 and 5xx; SPEC requires those to be learner-safe errors, so only "endpoint disabled/absent" statuses fail open. 403 is the reference's gateway case; 404/405/501 are the other HTTP statuses a gateway uses for a route it does not serve or a method it does not implement. All four are tested (`tests/test_http_provider_failures.py`); README "Behaviour and data" lists them. | existing | — |
| ST-1 | major | REQUIRED-FIX | fixed (docs; integration deferred per plan) | README no longer claims rows are deleted with the account: states that retirement keeps the user row, and a new "Known limitations" section documents the missing `USER_RETIRE_LMS_MISC` receiver with a copyable manual deletion command. A retirement receiver is a plan non-goal (IMPLEMENTATION_PLAN "non-goals": documented follow-up); adding it would add a new platform signal adapter outside the approved scope. | `tests/test_readme.py::test_storage_note_does_not_claim_account_retirement_deletes_conversations`, `::test_known_limitations_cover_retirement_with_a_manual_deletion_step` | `review-round-1-readme-retirement-overview.log` |
| ST-2 | minor | REQUIRED-FIX | fixed | OEP-30 docstrings: `Conversation` `.. no_pii:`; `Message` `.. pii:` (free-text questions/answers), `.. pii_types: other`, `.. pii_retirement: retained` (matches the documented retirement limitation). No schema/migration change. | `tests/test_models.py` (4 cases) | `review-round-1-pii-annotations.log` |
| ST-3 | minor | JUDGMENT | partly fixed, rest justified | The inaccurate "under 4000" is fixed (S2). The remaining literals are fixed learner strings and docstrings for limits that SPEC §4 fixes; `errors.py` cannot import the constants from `conversations`/`providers` without an import cycle (both import `errors`), and every limit has a boundary test with independent literal expectations, so a constant change without a message change fails the suite. | existing boundary tests | — |
| ST-4 | minor | JUDGMENT | fixed | Authentication check extracted to `access._require_authenticated`, called by `assistant_config_for` and (before the course lookup, so anonymous requests never reach the modulestore) by `authorize`. Behaviour unchanged. | existing `tests/test_http_access.py`, `tests/test_tab.py` | full suite |
| ST-5 | minor | JUDGMENT | kept, justified | `errors.ERRORS` is the single code table; `AssistantError(code)` looks the code up at construction. Every one of the 16 codes in `ERRORS` is asserted by name in the HTTP/provider tests (`grep` of `tests/`), so a misspelt code at a raise site fails a test rather than shipping. An enum would add a second spelling of the wire codes the JSON clients see. | existing | — |
| ST-6 | minor | JUDGMENT | kept, justified | `conversations.ask` (~45 lines) is the documented concurrency protocol (IMPLEMENTATION_PLAN §5): read epoch -> build payload -> gateway outside a transaction -> locked epoch check + append + trim. Keeping the steps in one function keeps the epoch read and its check visible together; prompt assembly and trimming already live in `_system_prompt` / `_drop_messages_beyond_limit`. | existing | — |
| ST-7 | minor | JUDGMENT | fixed | `views.py` no longer imports the ORM model; it compares against `conversations.ASSISTANT_ROLE` (the `ChatMessage` role values `USER_ROLE`/`ASSISTANT_ROLE`). | existing `tests/test_markdown_rendering.py`, HTTP suites | full suite |
| ST-8 | minor | JUDGMENT | kept, justified | The `httpx` log filter must be active before the first gateway call in any process and must not depend on operator `LOGGING` config (SPEC §10: no gateway URL in logs). It drops only records emitted while this module's `ContextVar` is set (inside `reply`), so other `httpx` users are unaffected; the ContextVar is per-thread/task, not shared mutable state. Covered by `test_successful_ask_logs_no_gateway_url_or_key`. | existing | — |
| ST-9 | minor | JUDGMENT | fixed | `data-max-question-length` (unused by the JS) removed from the template and the fragment context together with `maxlength` (S1). | `tests/test_tab_fragment.py` (assertion removed), S1 DOM test | `review-round-1-question-not-truncated.log` |
| ST-10 | minor | JUDGMENT | kept, justified | SPEC §5 ships translations only "if any are used"; the package ships no catalogs, so learner text is English everywhere. Marking the Python error table and the JS strings would need `gettext_lazy` in `errors.py` and the LMS JS i18n catalog in the legacy page — a translation feature, which the plan lists as a non-goal. Documented in README "Known limitations" ("No translations"). | `tests/test_readme.py::test_known_limitations_cover_retirement_with_a_manual_deletion_step` (mentions translations) | — |
| ST-11 | minor | JUDGMENT | fixed | `access.py` imports from `configuration` merged into one statement; broad-except suppressions use the edx spelling `# pylint: disable=broad-except` everywhere; `_is_flagged` has a single `except` (fail open for disabled-endpoint statuses, else map the error). No lint stage added (the repo has no linter config; out of scope). | existing provider/moderation tests | full suite |
| ST-12 | minor | JUDGMENT | kept, justified | Each HTTP test module is a self-contained seam spec with its own course settings and helpers tuned to that behaviour (e.g. `include_course_overview` off in ask tests, on in overview tests); the shared parts that are real infrastructure (`fake_lms`, `gateway` fixture, Django client) already live in `tests/conftest.py`/`tests/fake_*.py`. Moving per-module helpers into `conftest.py` is test refactoring with no behaviour gain and would couple unrelated modules. | — | — |

Evidence: red/green logs `artifacts/tdd/review-round-1-*.log`; full `scripts/test.sh` after the fixes: python 371, wheel 100, sdist 100, DOM 45 passed; 0 failed, 0 skipped. Acceptance behaviour changed (S1, S2, S3), so step 7 (fresh spec re-review) applies after step-4 verification.

Standards judgment calls kept (justifications above, each confirmed against code/tests by the round-2 standards reviewer): ST-3 (literal limits in learner strings; import cycle; boundary tests pin them), ST-5 (string error codes; all 16 asserted by name), ST-6 (`conversations.ask` keeps the concurrency protocol in one place), ST-8 (ContextVar-gated `httpx` log filter), ST-10 (no translations; plan non-goal, documented), ST-12 (per-module test helpers).

## Round 2

- Reviewed HEAD `1e99f1f` (code = `67bef51`), both axes in fresh parallel contexts. Reports: `artifacts/review/standards-round-2.md`, `artifacts/review/spec-round-2.md`.
- Standards: GATE: PASS. REQUIRED-FIX remaining 0; ST-1/ST-2 resolved and test-covered; ST-4/7/9/11 fixed; ST-3/5/6/8/10/12 justifications accepted. Two ungraded observations, no action: `conversations.py` uses both `USER_ROLE`/`ASSISTANT_ROLE` aliases and `Message.USER`/`Message.ASSISTANT` (same values, persistence vs interface); `assistant.js` `initAssistant` is long but follows the ES5 closure-per-root pattern with named inner functions.
- Spec: GATE: PASS. S1-S4 resolved, S5 justification accepted. Explicit checks re-run: changes in this repo only; no chatgpt-xblock dependency/import/vendored resolver; SPEC §4 limits exact (table in the report); `openai` the only declared conflict; access control, isolation, CSRF and secret-leak checks verified against tests. One ungraded observation: the 1-hour overview cache can keep a newly hidden/restricted chapter title in the prompt for up to an hour (content was learner-visible when cached; README "Course overview freshness" mentions only released/renamed chapters). Left as a documented limitation; not a gate item.
- Dispositions: no new findings, so no fix round 2.

## Gates (PROMPT.md section 4.5)

| gate | result |
|---|---|
| no unresolved spec omissions | pass (spec round 2: none) |
| no authorization/isolation vulnerabilities | pass (checked against tests in both rounds) |
| no secret leaks | pass (leak tests on responses, INFO logs, page, prompt) |
| no reference-checkout modifications | pass (both HEADs unchanged, `git status --short` empty) |
| no failing or skipped-as-proof checks | pass (616 passed, 0 failed, 0 skipped; all JUnit `skipped="0"`) |

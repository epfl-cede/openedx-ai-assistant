# Spec review: round 2

- Axis: SPEC (`SPEC.md`). Reviewer: fresh step-5 spec subagent. The review was read-only; this file is the only write and it is not committed.
- Fixed point: `BASE_SHA` = `347587b0439c2102dda21ad1444bd49e8e1e2a81`.
- Reviewed HEAD: `1e99f1f` on branch `claude/init-implementation`. The code was last changed at `67bef51`. `git status --short` is clean and nothing is staged.
- `git diff BASE_SHA...HEAD` is non-empty: 100 files, +15105/−5.
- The `code-review` skill was not found on this VM, so the review was done by hand against SPEC.md and PROMPT.md section 4.
- Prior round: `artifacts/review/spec-round-1.md` (S1–S5), with dispositions in `REVIEW.md` and `artifacts/review/dispositions-round-1.md`.

## `git log BASE_SHA..HEAD --oneline`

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

Commit subjects are shortened.

## Round-1 findings re-checked

- **S1: resolved.**
  - `maxlength` and `data-max-question-length` were removed from `templates/openedx_ai_assistant/assistant.html`.
  - The JS sends `question.value` whole.
  - `tests/dom/test_chat_ui.py::test_oversized_question_is_sent_whole_and_kept_when_the_server_rejects_it` checks a 4126-character question. It asserts that the request body equals the full question, that the server message is shown, that the question is restored and that the transcript is unchanged.
  - `test_tab_fragment.py` asserts that the textarea has no `maxlength`.
- **S2: resolved.** `errors.py:19-22` now reads "at most 4000 characters". This is asserted by `test_http_ask.py::test_question_too_long_message_states_the_inclusive_4000_character_limit`.
- **S3: resolved.**
  - `course_overview.py:119-130` now also skips blocks with `start > now` and blocks with a nonempty `group_access`, together with their children.
  - `start` and `group_access` are verified as `InheritanceMixin` fields at `EDX_PLATFORM_SHA` (`inheritance.py:41,83`) by `test_lms_signatures.py`.
  - The behaviour is tested by `test_unreleased_and_group_restricted_blocks_stay_out_of_the_prompt`, which includes the `{50: []}` non-restriction case.
  - README :107 and IMPLEMENTATION_PLAN :324 were updated.
- **S4: resolved.** `tests/test_migrations.py::test_migrations_roll_back_to_zero_and_forward_again` migrates to zero and forward again with table introspection.
- **S5: justification accepted.**
  - The reference fails open on every exception except authentication errors (`chatgptxblock.py:556-569`). It would therefore also skip moderation on timeouts, 429 and 5xx, which conflicts with SPEC §2: "Every other failure becomes a stable learner-safe error."
  - Limiting fail-open to the "endpoint absent or disabled" statuses 403/404/405/501 is concrete, all four statuses are tested, and the README documents them.

## Explicit verifications

- **All changes are in this repo only.**
  - edx-platform HEAD is `83d5f8a…` and chatgpt-xblock HEAD is `35c8aeb…`. Both match `AGENT_HANDOFF.md` and both checkouts have a clean `git status`.
  - Build output (`dist/`, `*.egg-info`, `.cache`, `.baseline`) is ignored and not tracked.
- **No chatgpt-xblock dependency, import or vendored resolver.**
  - In the package, the only mention is a comment at `configuration.py:13`.
  - `pyproject.toml` has no reference to it.
  - The tests that mention it are scanners and negative checks (`test_packaging.py`, `tests/install/…`, `test_readme.py`, `test_configuration.py`).
  - The reference registers only `xblock.v1` (`setup.py:39-43`), so it adds no tab and there is no duplicate menu entry.
- **SPEC §4 limits match exactly.**

  | SPEC §4 limit | Code |
  |---|---|
  | Provider request timeout 30 s, `max_retries` 0 | `providers.py:22,61-62` |
  | Question: strip, then 1..4000 characters, rejected and never truncated | `conversations.py:67-71` |
  | Stored message: at most 16000 characters | `conversations.py:87` |
  | Stored history: last 50 messages; provider payload: last 20 | `conversations.py:27-28,77-83,128-137` |
  | `max_tokens` 1..4000, default 500 | `configuration.py:16-17,71-79` |
  | `context_text` at most 4000 characters after strip | `configuration.py:81-83` |
  | Course overview: 2500 characters, 30 chapters, 12 subsections | `course_overview.py:24-29` |

  The boundary tests still exist and none of these tests changed in round 1 except the new ones.
- **The `openai` exception is the only declared conflict.** `test_dependency_resolution.py` is unchanged since round 1. It runs pip `--dry-run` against `base.txt`: with all pins the only conflict cause is `openai`, and with the `openai` pin dropped resolution succeeds. `pyproject.toml` declares `openai>=1,<3`. The README upgrade note is tested.
- **Security, access control, isolation and secrets, checked against the tests.**
  - Every endpoint refuses access in these cases: anonymous, unenrolled, public course, other-course learner, unknown course and unparsable key. The page answers `Http404` in the same cases.
  - Course staff who are not enrolled are tested for history, reset and the page. Global staff are tested for history.
  - CSRF: 5 tests use `enforce_csrf_checks`, and the code has no `csrf_exempt`, `mark_safe` or `|safe`.
  - Learner A/B and course A/B isolation, request-parameter manipulation, and browser-supplied history/roles are all tested.
  - A test confirms that the gateway is called outside any database transaction.
  - Leak checks cover the key, URL, model, exception classes and gateway body in responses, INFO logs, page and prompt.
  - The fake `EnrolledTab.is_enabled` is a verbatim copy of the baseline (`courseware/tabs.py:25-28`).
  - No gaps were found.
- **Test evidence.** All four JUnit files report `skipped="0"`. `TEST_RESULTS.md` records GREEN on `c355be0`. Commits after `67bef51` change no code.

## Findings

| id | severity | location | summary | class |
|---|---|---|---|---|
| — | — | — | No new findings. All five round-1 spec findings are resolved or acceptably justified. | — |

Non-blocking observation, not a finding: the overview cache lasts one hour (the reference has the same TTL). So a chapter that staff newly hide or restrict can stay in the system prompt for up to an hour. The README "Course overview freshness" note mentions only newly released or renamed chapters. The content was learner-visible when it was cached, so SPEC §2 ("never include instructor-only course content") is not violated in substance. It would be worth widening that sentence when the README is next edited.

REQUIRED-FIX: none. JUDGMENT: S5 (carried over from round 1), with an acceptable justification in REVIEW.md.

GATE: PASS

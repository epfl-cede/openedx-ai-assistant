# Spec review — round 1

- Axis: SPEC (`SPEC.md`); reviewer: fresh step-5 spec subagent (read-only; this file is the only write, not committed).
- Fixed point: `BASE_SHA` = `347587b0439c2102dda21ad1444bd49e8e1e2a81`; reviewed HEAD = `880df13` (branch `claude/init-implementation`, `git status --short` clean).
- `git diff BASE_SHA...HEAD`: non-empty (87 files, +14458/−5).
- `code-review` skill: not found on this VM (`find ~ -path '*skills*' -name SKILL.md | grep -i review` returned nothing); review done manually against SPEC.md.
- Prior rounds: none (`artifacts/review/` did not exist; there is no `REVIEW.md`).

## `git log BASE_SHA..HEAD --oneline`

```
880df13 Step 4 verification (initial) on 99bb48e: GREEN
99bb48e Handoff: slice 18 pushed (9a966d4); all slices done, next step 4 verification
9a966d4 Slice 18 operator-docs
7d205a6 Handoff: slice 17 pushed (8598f2c); next slice 18 operator-docs
8598f2c Slice 17 dist-install-independence
aeeacd0 Handoff: slice 16 pushed (bf4839a); next slice 17 dist-install-independence
bf4839a Slice 16 browser-reset-sanitize-legacy
e6cc260 Slice 15 browser-chat-ui
04bc4f2 Slice 14 tab-fragment-page
dfcd2a5 Slice 13 assistant-markdown-rendering
618469d Slice 12 reset-isolation-concurrency
6008797 Slice 11 course-overview-context
40bcf56 Handoff: slice 10 push workaround (ssh-agent socket hang)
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

(Subjects shortened after the slice name.)

## Explicit verifications

- **All changes in this repo only.** `~/src/edx-platform` HEAD `83d5f8a…` and `~/src/chatgpt-xblock` HEAD `35c8aeb…` match AGENT_HANDOFF, and both `git status --short` outputs are empty. The diff touches only this checkout.
- **No chatgpt-xblock dependency, import or vendored resolver.** `pyproject.toml` dependencies and extras do not name it. A grep of the shipped and test sources finds only comments, test scanners and the README test. `configuration.py` is this package's own parser (no `resolve_endpoint`). Tests: `tests/test_packaging.py::test_distribution_declares_no_chatgpt_xblock_dependency`, `tests/install/test_installed_distribution.py` (`chatgptxblock` not importable, metadata/import scans, `test_artifact_ships_no_copy_of_the_reference_ai_endpoint`). These run for both the wheel and the sdist.
- **Section 4 limits match exactly.** All of these values match SPEC section 4:
  - timeout 30 / `max_retries` 0: `providers.py:155,196`
  - question 1..4000 after strip, rejected and not truncated: `conversations.py:65-69`
  - stored message 16000: `conversations.py:86`
  - stored history 50 and payload 20: `conversations.py:27-28,74,124-133`
  - `max_tokens` 1..4000, default 500: `configuration.py:16-17,71-79`
  - `context_text` ≤ 4000: `configuration.py:81-83`
  - overview 2500/30/12: `course_overview.py:23-28`

  Each limit has a boundary test: `test_providers.py` (timeout, retries, `max_tokens`); `test_http_ask.py` (4000/4001/blank); `test_http_history_bounds.py` (50, 20, 16000/20000); `test_configuration.py` (`max_tokens`, `context_text`); `test_course_overview_context.py` (2500/30/12). The server side is correct. See S1 for the client-side deviation.
- **`openai` is the only declared conflict.** `tests/test_dependency_resolution.py` runs pip `--dry-run` against every pin in `base.txt`. With all pins, the conflict causes are only `openai`. With only the `openai` pin dropped, resolution succeeds with zero other version mismatches. The `base.txt` pin is asserted as `openai==0.28.1`. The README upgrade note is tested in `test_readme.py`.
- **Security, access control, isolation and secrets: checked against the actual tests.**
  - Anonymous, unenrolled, public-course, other-course, unknown and unparsable course: covered for history (`test_http_access.py`), ask (`test_http_ask.py`), reset (`test_http_reset_isolation.py`), page/fragment (`test_tab_fragment.py`, Http404) and tab enablement (`test_tab.py`).
  - Non-members do not learn the configuration state.
  - CSRF uses `Client(enforce_csrf_checks=True)` for ask and reset. Missing token → 403 and nothing stored.
  - Learner A/B and course A/B isolation, including request-parameter manipulation (`test_history_request_parameters_cannot_select_another_learner`) and course-B settings use (`test_course_b_question_uses_course_b_settings_and_history_only`).
  - Browser-supplied history and roles are ignored (`test_browser_supplied_history_and_roles_are_ignored`).
  - No transaction is open during the gateway call (`test_gateway_is_called_outside_any_database_transaction`, transactional DB with `ATOMIC_REQUESTS=True`). Reset/ask race and interleaved asks are tested.
  - Secrets: the key, URL, model, exception class names and the gateway body are absent from error responses and INFO logs (`test_http_provider_failures.py` `LEAK_MARKERS`, `test_successful_ask_logs_no_gateway_url_or_key`), from the page (`test_page_exposes_no_provider_settings`), from history/ask responses (`test_responses_never_contain_course_settings`) and from the prompt (`test_prompt_never_contains_credentials_gateway_url_or_settings`). The key appears only in the Authorization header (`test_course_key_is_sent_only_in_the_authorization_header`).
  - Sanitization and escaping: `test_markdown_rendering.py`, `tests/dom/test_sanitization.py`, `test_user_html_is_shown_as_text`, `test_course_name_is_escaped`.

  No authorization, isolation or secret-leak gap was found.
- **Moderation.**
  - Ordering: moderation runs before the completion.
  - Fail-open: tested for 403/404/405/501.
  - Flagged questions: 422, with no completion and history unchanged.
  - Errors: every other moderation or completion failure maps to a stable learner-safe code.
- **Not counted as a finding:** `PR_BODY.md` (SPEC section 11) does not exist yet. It is a delivery-step artifact.

## Findings

| id | severity | location | summary | class |
|---|---|---|---|---|
| S1 | major | `openedx_ai_assistant/templates/openedx_ai_assistant/assistant.html:36` (asserted by `tests/test_tab_fragment.py:258`) | `<textarea maxlength="4000">` makes Chromium silently cut pasted or typed text to 4000 UTF-16 code units, measured before the strip. The cut question is then sent. Astral characters and surrounding whitespace also make the client cap differ from the server rule. This contradicts SPEC §4 "oversized ones are rejected, never truncated" and the README Limits row ("never truncated"). No DOM test covers an oversized question. Fix: drop the hard `maxlength`, or replace it with a non-truncating client check that shows the `question_too_long` message, and add a DOM test. | REQUIRED-FIX |
| S2 | minor | `openedx_ai_assistant/errors.py:208-211` | The learner message says "keep it under 4000 characters", but SPEC §4 allows "1 to 4000 characters after strip", so 4000 is accepted. The message is inaccurate at the boundary. Say "at most 4000 characters". | REQUIRED-FIX |
| S3 | minor | `openedx_ai_assistant/course_overview.py:117-121`; `README.md:107` | The overview filters only `visible_to_staff_only` and `hide_from_toc`. Titles of unreleased chapters/subsections and of content-group/cohort-restricted subsections still enter a per-course (not per-user) cached prompt. SPEC §2: "Never include instructor-only course content". The README calls these "titles of visible chapters and subsections". This matches the reference and is recorded as an open question at `IMPLEMENTATION_PLAN.md:324`, but it needs either a fix or a justification in REVIEW.md, and the README wording should be corrected. | JUDGMENT |
| S4 | minor | `tests/test_migrations.py:8-10` | SPEC §10 says "Migrations are deterministic, additive, documented, and reversible". Only `makemigrations --check` is tested. No test migrates `openedx_ai_assistant` back to `zero` and forward again, although the README rollback relies on it. `CreateModel` is auto-reversible, so the risk is low. | JUDGMENT |
| S5 | minor | `openedx_ai_assistant/providers.py:159,216-219` | Fail-open statuses are `{403, 404, 405, 501}`, while the reference's gateway case is 403 and the reference fails open on every non-auth exception. SPEC §2 says "fail open exactly as the reference does … Every other failure becomes a stable learner-safe error". Narrowing to "disabled endpoint" statuses is a defensible reading (plan line 190), but the widening beyond 403 needs a recorded justification in REVIEW.md. | JUDGMENT |

REQUIRED-FIX: S1, S2. JUDGMENT without a recorded justification: S3, S4, S5 (REVIEW.md is absent).

GATE: FAIL

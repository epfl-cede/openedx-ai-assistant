# REVIEW — openedx-ai-assistant

Aggregated review record for fix round 1.

- Fixed point: `BASE_SHA = 347587b0439c2102dda21ad1444bd49e8e1e2a81`
- HEAD reviewed: `a93a168790a2e0b9c8857ba3c0f9ff5dec6e047d`
- Branch: `deepseek/init-implementation`
- Detailed reports: `artifacts/review/standards-round-1.md`,
  `artifacts/review/spec-round-1.md`
- Commit list (62 commits): recorded in both reports.

## Triage dispositions

### Correctness / security / missing-test / spec findings (MUST fix)

| Ref | Finding | Disposition |
|---|---|---|
| STANDARDS 1 / SPEC S1 | empty/None/non-string completion content -> TypeError -> 500 | FIXED (`dd84df2`) |
| SPEC S2 | `tabs.is_enabled` unguarded `other_course_settings` | FIXED (`dd84df2`) |
| SPEC S3 | `history`/`reset` missing not-configured/malformed errors | FIXED (`dd84df2`) |
| STANDARDS 8 | missing moderation rate-limit/connection/malformed tests | FIXED (tests in `dd84df2`) |

### Standards judgment calls

| Ref | Finding | Disposition |
|---|---|---|
| STANDARDS 2 | `moderate()` `results[0]` unguarded | FIXED (`dd84df2`) |
| STANDARDS 4 | duplicated `_course_key_or_404` | FIXED (`dd84df2`, single helper in `views.py`) |
| STANDARDS 6 | unused `model_name`/`max_tokens` properties | FIXED (`dd84df2`, removed) |
| STANDARDS 6 | unused `get_course_with_access` adapter | FIXED (`dd84df2`, dropped; plan §2.4 + signature test + handoff updated) |
| STANDARDS 3 | tab authz duplicates `access.py` | JUSTIFIED |
| STANDARDS 5 | duplicated test fakes | JUSTIFIED |
| STANDARDS 7 | ~200-line `mount()` + `SEND_ERROR_TEXT` duplicate | JUSTIFIED |

## Justifications

- **STANDARDS 3 (tab authz duplication).** `AIAssistantTab.is_enabled` already
  holds the loaded course block (`course`), so it checks enrollment/staff
  directly against that block. Routing it through
  `access.is_enrolled_or_staff(user, course.id)` would re-fetch the course via
  `lms.get_course` on every tab render (a second modulestore round-trip) for no
  benefit. `access.py` remains the single spelling for the HTTP views, where
  only a course key is available and the course must be fetched anyway.

- **STANDARDS 5 (duplicated test fakes).** The three small fixtures are
  intentionally local per vertical slice and differ subtly per module
  (`test_ask`'s fake also fakes `openai.OpenAI`; `test_fragment`/`test_history`/
  `test_reset` only fake `lms.py`). Extracting them into a shared helper would
  be a broad no-behavior refactor with more coupling than the ~20 duplicated
  lines justify; the seam is already stable and source-verified in
  `tests/fake_lms.py` / `tests/fake_openai.py`.

- **STANDARDS 7 (front-end size/duplication).** `ai-assistant.js` is a single
  plain browser script with no bundler or module system (SPEC section 2
  legacy-Chrome requirement). `mount()` is the one browser bootstrap that wires
  the shipped DOM; splitting it would add module plumbing without changing
  behavior. `SEND_ERROR_TEXT` duplicates `PROVIDER_ERROR_MESSAGE` because the
  fragment template deliberately renders only the safe `course_key`/state (no
  server-side constant is injected), and the JS needs a fixed fallback when a
  non-2xx response has no `error` field. Both are safe literals and the DOM
  tests assert the rendered behavior.

## Fix evidence

- Red/green TDD logs: `artifacts/tdd/review-fix-1-red.log` (18 failing new
  regression tests), `artifacts/tdd/review-fix-1-green.log` (100 passed over
  the affected files).
- Full Python stage after fixes: 222 passed (independence + security scans
  passed); see `AGENT_HANDOFF.md`.
- Review-report commit: `f19991a`. Fix commit: `dd84df2`. Handoff/HEAD
  finalized in a follow-up commit.

---

## Round 2 (final spec re-review)

A fresh Spec reviewer re-reviewed after the round-1 fixes changed acceptance
behavior (S1/S2/S3). Full report: `artifacts/review/spec-round-2.md`.

Round-1 findings, all RESOLVED:

- **S1** — `providers.py` `complete()` raises stable `ProviderError` for
  None/empty/non-string content (`tests/test_providers.py`).
- **S2** — `tabs.py` guards `other_course_settings` via `getattr(..., None)
  or {}` + `isinstance(..., dict)` (`tests/test_tab_enablement.py`).
- **S3** — `views.py` `_resolve_configuration_or_error` gates `history`/
  `reset` like `ask` (404 not-configured / 400 malformed;
  `tests/test_history.py` / `tests/test_reset.py`).

Standing verifications all pass: repo-only changes; no `chatgpt-xblock`
dependency/import/vendored `ai_endpoint`; SPEC §4 limits exact; `openai` is the
only declared conflict with `base.txt`. New findings: none.

**Final verdict: OK** — all findings resolved or justified; no unresolved
critical correctness/security issue.

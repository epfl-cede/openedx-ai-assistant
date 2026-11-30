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
| STANDARDS 1 / SPEC S1 | empty/None/non-string completion content -> TypeError -> 500 | FIXED |
| SPEC S2 | `tabs.is_enabled` unguarded `other_course_settings` | FIXED |
| SPEC S3 | `history`/`reset` missing not-configured/malformed errors | FIXED |
| STANDARDS 8 | missing moderation rate-limit/connection/malformed tests | FIXED (tests added) |

### Standards judgment calls

| Ref | Finding | Disposition |
|---|---|---|
| STANDARDS 2 | `moderate()` `results[0]` unguarded | FIXED |
| STANDARDS 4 | duplicated `_course_key_or_404` | FIXED (single helper in `views.py`) |
| STANDARDS 6 | unused `model_name`/`max_tokens` properties | FIXED (removed) |
| STANDARDS 6 | unused `get_course_with_access` adapter | FIXED (dropped; plan §2.4 + signature test + handoff updated) |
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

- Red/green TDD logs: `artifacts/tdd/review-fix-1-*.log`
- Final test counts and commit SHAs recorded in `AGENT_HANDOFF.md` and the
  final verification run.

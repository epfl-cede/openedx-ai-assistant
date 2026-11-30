# Spec review — round 2 (final re-review)

Axis: `SPEC.md` (product contract). Final re-review after review-fix round 1
changed acceptance behavior (S1/S2/S3 fixes landed in `dd84df2`).
Fixed point: `BASE_SHA = 347587b0439c2102dda21ad1444bd49e8e1e2a81`.

## Round-1 findings disposition

- **S1 (major — empty/None/non-string completion content -> 500): RESOLVED.**
  `openedx_ai_assistant/providers.py` `complete()` raises the stable
  `ProviderError` for None/empty/non-string content instead of returning it
  verbatim. Covered by tests in `tests/test_providers.py`.

- **S2 (minor — unguarded `course.other_course_settings`): RESOLVED.**
  `openedx_ai_assistant/tabs.py` guards `other_course_settings` via
  `getattr(..., None) or {}` plus `isinstance(..., dict)`. Covered by tests in
  `tests/test_tab_enablement.py`.

- **S3 (minor — history/reset missing not-configured/malformed errors):
  RESOLVED.** `openedx_ai_assistant/views.py`
  `_resolve_configuration_or_error` now gates `history`/`reset` exactly like
  `ask` — 404 not-configured / 400 malformed. Covered by
  `tests/test_history.py` and `tests/test_reset.py`.

## Standing verifications

- (a) All changes are in this repo only; no reference-checkout modification.
- (b) No `chatgpt-xblock` dependency, import, or vendored `ai_endpoint`;
  independence scan passes.
- (c) Limits match SPEC §4 exactly (30 s timeout, `max_retries=0`, question
  1..4000, stored message 16000, stored history 50, provider payload 20,
  `max_tokens` 1..4000, `context_text` 4000, overview 2500/30/12).
- (d) `openai` is the only declared conflict with `base.txt` (dependency
  resolver proves it).

ALL PASS.

## New findings

None.

## Merge verdict

OK.

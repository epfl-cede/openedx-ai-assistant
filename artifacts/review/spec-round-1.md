# Spec review — round 1

Axis: `SPEC.md` (product contract). Missing/partial requirements, scope creep,
and wrong-looking behavior only. Each finding quotes the controlling SPEC line.
Fixed point: `BASE_SHA = 347587b0439c2102dda21ad1444bd49e8e1e2a81`.
HEAD reviewed: `a93a168790a2e0b9c8857ba3c0f9ff5dec6e047d`.

Commit list (`git log BASE_SHA..HEAD --oneline`): identical to
`artifacts/review/standards-round-1.md` (same reviewed range, 62 commits).

## Boundary checks

- All changes are in this repo only; no reference-checkout modification.
- No `chatgpt-xblock` dependency, import, or vendored resolver (independence
  scan passes).
- Limits match SPEC section 4 exactly (30 s timeout, `max_retries=0`,
  question 1..4000, stored message 16000, stored history 50, provider payload
  20, `max_tokens` 1..4000, `context_text` 4000, overview 2500/30/12).
- `openai` is the only declared conflict with `base.txt` (dependency resolver
  proves it).

## Findings

### S1. major — empty/unknown completion content -> 500

- `openedx_ai_assistant/providers.py:149` returns `response.choices[0].message.content`
  verbatim; `conversations.py:152` slices it as text outside the provider
  guard.

Spec: section 10 "Empty or unknown provider responses are handled safely";
section 2/9 "malformed-response failures ... become a stable learner-safe
error." Duplicate of standards finding 1.

### S2. minor — tab reads `course.other_course_settings` without guard

- `openedx_ai_assistant/tabs.py:49` calls
  `course.other_course_settings.get("ai_assistant")`, unlike
  `configuration.resolve()` which guards with
  `getattr(..., None) or {}` + `isinstance(..., dict)`.

Spec: section 3 — a section that is missing or not an object is an
"incomplete configuration" (tab disabled), never an exception.

### S3. minor — history/reset do not return the "not configured" error

- `openedx_ai_assistant/views.py:70` (history) and `:87` (reset) authorize and
  proceed without resolving configuration; only `ask` returns the
  learner-safe error for incomplete/malformed configuration.

Spec: section 3 — "the endpoints return a learner-safe 'not configured'
error" for incomplete configuration (and a learner-safe error for malformed).

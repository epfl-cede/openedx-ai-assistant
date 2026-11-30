# Standards review — round 1

Axis: project/edx-platform coding standards + Fowler smell baseline (code-review skill).
Fixed point: `BASE_SHA = 347587b0439c2102dda21ad1444bd49e8e1e2a81`.
HEAD reviewed: `a93a168790a2e0b9c8857ba3c0f9ff5dec6e047d`.

Commit list (`git log BASE_SHA..HEAD --oneline`):

```text
a93a168 Verify full test matrix green (step 4)
fd77dd6 Mark slice 28 done in handoff
4098afd Slice 28: README docs checklist (red -> green)
82e9bec Mark slice 27 done in handoff
f8dccf3 Slice 27: security scan + learner-safe error tests (red -> green)
64a6152 Mark slice 26 done in handoff
98995c9 Slice 26: dependency resolution vs base.txt (red -> green)
daf9b9a Mark slice 25 done in handoff
09a350e Slice 25: independence scan (red -> green)
9e9a488 Mark slice 24 done in handoff
53c31d8 Slice 24: packaging build/install (red -> green)
a916d3f Mark slice 23 done in handoff
b144dd4 Slice 23: legacy smoke — RequireJS before plugin assets (red -> green)
fd9f290 Mark slice 22 done in handoff
89758df Slice 22: DOM reset interaction (red -> green)
a16aa77 Mark slice 21 done in handoff
a8a2230 Slice 21: DOM ask interaction (red -> green)
8c2e763 Mark slice 20 done in handoff
e526405 Slice 20: DOM render of real page against mocked HTTP (red -> green)
f36e59f Mark slice 19 done in handoff
ac9f1d9 Slice 19: generic course-tab page fragment (red -> green)
5a87e0d Mark slice 18 done in handoff
21036cd Slice 18: cross-course/cross-user isolation tests (red -> green)
9b7b0a4 Mark slice 17 done in handoff
67ecb5e Slice 17: reset HTTP endpoint (red -> green)
771ed24 Mark slice 16 done in handoff
b608ece Slice 16: history HTTP endpoint (red -> green)
f861835 Mark slice 15 done in handoff
ef5878f Slice 15: ask HTTP endpoint (red -> green)
a59231e Mark slice 14 done in handoff
33556fa Slice 14: concurrency (red -> green)
b1d48ea Mark slice 13 done in handoff
848c274 Slice 13: SPEC section 4 limits (red -> green)
fbed963 Mark slice 12 done in handoff
72932e0 Slice 12: system prompt + public course overview (red -> green)
f1ec5be Mark slice 11 done in handoff
06bd71b Slice 11: moderation guardrails (red -> green)
c4308f0 Update handoff HEAD after tidy commit
d83cc36 Tidy blank line in providers
c0895e9 Mark slice 10 done in handoff
f6f33af Slice 10: chat provider-failure path (red -> green)
3b7c68a Mark slice 9 done in handoff
075aa10 Slice 9: conversations.chat happy path (red -> green)
4680eaa Mark slice 8 done in handoff
8405c8c Slice 8: OpenAI adapter client construction (red -> green)
19ba53f Mark slice 7 done in handoff
407c63f Slice 7: conversations.history returns server-truth messages (red -> green)
aa1ce66 Mark slice 6 done in handoff
d9c7837 Slice 6: Conversation/ConversationMessage persistence models (red -> green)
e19d119 Mark slice 5 done in handoff
afb510b Slice 5: tab enablement matrix (red -> green)
90fbe84 Mark slice 4 done in handoff
1b3321f Slice 4: tab attributes + course-tab entry-point discovery (red -> green)
c323e2d Mark slice 3 done in handoff
052e0e9 Slice 3: pure course-configuration validator (red -> green)
f83f627 Mark slice 2 done in handoff
4e4f49b Add lms.py seam + source-verified signature test (slice 2)
401ef48 Mark slice 1 done in handoff
9d42a42 Add packaging metadata and package skeleton (slice 1 green)
1e4e1a9 Add slice 1 packaging test (red) and test runner
c053286 Add implementation plan and handoff update
21a2cd6 Add reconnaissance handoff with pins and integration pointers
```

## Findings

### 1. major (HARD) — unguarded non-string completion content -> TypeError -> unhandled 500

- `openedx_ai_assistant/providers.py:149` — `complete()` returns
  `response.choices[0].message.content` verbatim.
- `openedx_ai_assistant/conversations.py:152` — `assistant_text[:16000]` runs
  **outside** the provider `try/except`, so `None`/non-string content raises
  `TypeError`.
- `openedx_ai_assistant/views.py:139-141` — the `ask` view catches only
  `FlaggedInputError`/`ProviderError`, so the uncaught `TypeError` becomes a
  500 with no stable learner-safe error.

Standard: SPEC section 10 ("Empty or unknown provider responses are handled
safely") + section 2/9 malformed-response safe errors. Hard violation because
it is an unhandled 500 and raw content can reach the response.

### 2. minor (judgment) — `moderate()` results[0] unguarded

- `openedx_ai_assistant/providers.py:129` — `response.results[0].flagged`
  outside the SDK `try/except`; empty/malformed `results` raises `IndexError`
  and escapes as a 500.

The docstring already promises malformed responses collapse to
`ProviderError`; the guard is missing.

### 3. minor (judgment) — tab authz duplicates `access.py`

- `openedx_ai_assistant/tabs.py:43-44` re-spells the authenticated +
  enrolled-or-staff rule already owned by `access.py:23-44`.

### 4. minor (judgment) — duplicated `_course_key_or_404`

- `openedx_ai_assistant/views.py:61-66` and
  `openedx_ai_assistant/fragments.py:49-54` are identical helpers.

### 5. minor (judgment) — duplicated test fakes

- `_install_lms` / `_course` / `_install_fake_openai` are repeated across
  `tests/test_ask.py`, `tests/test_history.py`, `tests/test_reset.py`,
  `tests/test_fragment.py`, `tests/test_isolation.py`,
  `tests/test_security.py`.

### 6. minor (judgment) — dead code

- `openedx_ai_assistant/lms.py` — `get_course_with_access` adapter is unused.
- `openedx_ai_assistant/providers.py:99-106` — `model_name` / `max_tokens`
  properties are unused (the fields are read directly in `complete()`).

### 7. minor (judgment) — front-end size/duplication

- `openedx_ai_assistant/static/openedx_ai_assistant/js/ai-assistant.js` —
  ~200-line `mount()`; `SEND_ERROR_TEXT` duplicates `PROVIDER_ERROR_MESSAGE`.

### 8. minor (missing-test) — moderation coverage gap

- `tests/test_moderation.py:13` claims rate-limit/malformed moderation
  coverage, but only disabled-403 / auth-401 / timeout tests exist. SPEC
  section 9 requires rate-limit, connection, and malformed-response moderation
  cases.

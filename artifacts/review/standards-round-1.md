# Standards review — round 1

- Branch: `claude/init-implementation`; reviewed HEAD `880df13` (tree clean, nothing staged).
- Fixed point: BASE_SHA `347587b0439c2102dda21ad1444bd49e8e1e2a81`. `git diff BASE_SHA...HEAD` is non-empty (87 files, +14458/−5).
- Prior rounds: none (`artifacts/review/` and `REVIEW.md` did not exist), so no earlier findings to re-check.
- `code-review` skill: not found on this VM. I applied the Fowler baseline by hand.
- Standards applied: SPEC.md §6/§10, IMPLEMENTATION_PLAN.md, and edx-platform conventions at `83d5f8ad`. The edx-platform conventions are OEP-30 PII annotations (`.pii_annotations.yml`, `Makefile:182 pii_check`), user retirement signals (`USER_RETIRE_LMS_MISC`, e.g. `lms/djangoapps/survey/signals.py:12`), pylint-style suppressions, and i18n marking of user-facing strings.
- Tooling: the repo has no linter (no pylint, pycodestyle or isort config, and no lint stage in `scripts/test.sh`). Style findings are therefore reported, not skipped.

## Commits BASE_SHA..HEAD

```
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

## Findings

### HARD violations

| id | sev | location | summary | class |
|---|---|---|---|---|
| ST-1 | major | `README.md:129`; `openedx_ai_assistant/models.py:13-39` | The README says "Rows are deleted with the user account". Open edX does not delete `auth_user` rows: it retires (scrubs) them through the `USER_RETIRE_LMS_*` signals. After a learner is retired, their free-text questions and answers stay in the database. The README neither notes this nor lists it as a limitation (SPEC §2 requires documented operational limitations). Plan §non-goals defers retirement integration as "documented follow-up", but it is not documented. Fix: either add a `USER_RETIRE_LMS_MISC` receiver that deletes the user's conversations (same pattern as `survey/signals.py`), or correct the README claim and state the limitation. | REQUIRED-FIX |
| ST-2 | minor | `openedx_ai_assistant/models.py:13,28` | OEP-30: Django models in Open edX code carry `.. no_pii:` or `.. pii: / .. pii_types: / .. pii_retirement:` docstring annotations (`.pii_annotations.yml`, `make pii_check`). Neither model is annotated, and `Message.content` is learner free text. | REQUIRED-FIX |

### JUDGMENT calls

None of these has a justification yet, because no `REVIEW.md` exists.

| id | sev | location | summary | class |
|---|---|---|---|---|
| ST-3 | minor | `errors.py:21,33`; `conversations.py:41,56-58`; `course_overview.py:46-48` | **Duplicated Code / Comments.** Limits are hard-coded as literals in learner messages and docstrings ("4000", "30 seconds", "20", "16000", "50", "2500") instead of coming from the constants, so they can drift. "Keep it under 4000" is also slightly wrong, because exactly 4000 characters is accepted. | JUDGMENT |
| ST-4 | minor | `access.py:39-40` vs `access.py:60-61` | **Duplicated Code.** The authentication check appears twice. `authorize` repeats it so it runs before the course lookup. | JUDGMENT |
| ST-5 | minor | `errors.py:7-53`, used as bare strings in `access.py`, `views.py`, `conversations.py`, `providers.py:112` | **Primitive Obsession.** Error codes are untyped string literals: a typo becomes a runtime `KeyError` (HTTP 500) instead of an import error. | JUDGMENT |
| ST-6 | minor | `conversations.py:48-95` | **Long Function.** `ask` mixes question validation, prompt assembly, the provider call and log, truncation, and locked persistence and trim. | JUDGMENT |
| ST-7 | minor | `views.py:16,29` | **Insider Trading.** The HTTP layer imports the ORM model `Message` only to read a role constant from `ChatMessage`, which couples views to persistence. This goes against the SPEC §6 separation. | JUDGMENT |
| ST-8 | minor | `providers.py:28-40` | **Global Data / import-time side effect.** Importing the module installs a filter on the process-wide `httpx` logger, and a module-level ContextVar holds state. | JUDGMENT |
| ST-9 | minor | `templates/.../assistant.html:8`; `fragments.py:40` | **Lazy Element / Speculative Generality.** `data-max-question-length` is rendered and tested (`tests/test_tab_fragment.py:164`), but `assistant.js` never reads it. `maxlength` already covers the limit. | JUDGMENT |
| ST-10 | minor | `errors.py:7-53`; `assistant.js:16-25` vs the template's `{% trans %}` | **i18n convention, inconsistently applied.** Template strings and the tab title are marked for translation, but learner-facing error and status strings in Python and JS are not. | JUDGMENT |
| ST-11 | minor | `access.py:15-20`; `providers.py:75,87` vs `course_overview.py:68` | **Lint conventions.** There is no lint stage. The same module is imported twice (isort would merge the imports). Suppressions use two spellings: ruff-style `# noqa: BLE001` and edx's pylint `# pylint: disable=broad-except`. `_is_flagged` has two except branches that do the same thing. | JUDGMENT |
| ST-12 | minor | `tests/test_http_{access,ask,history_bounds,provider_failures,reset_isolation}.py`, `tests/test_tab*.py` | **Duplicated Code (tests).** `add_course`, `make_user`/`learner`, `learner_client`, `assert_error`, `ask`, `history_messages` and the `COMPLETE_SETTINGS` constants are redefined in 5–7 modules instead of shared through `conftest.py`. | JUDGMENT |

## Verdict

- REQUIRED-FIX: 2 (ST-1, ST-2).
- JUDGMENT without a recorded justification: 10 (ST-3 to ST-12).

GATE: FAIL

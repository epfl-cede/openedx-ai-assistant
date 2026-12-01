# Standards review: round 2

- Branch: `claude/init-implementation`. Reviewed HEAD `1e99f1f` (the round-1 code is `67bef51`). The tree was clean and nothing was staged.
- Fixed point: BASE_SHA `347587b0439c2102dda21ad1444bd49e8e1e2a81`. `git diff BASE_SHA...HEAD` is non-empty: 100 files, +15105/−5.
- `code-review` skill: not found on this VM. I applied the Fowler baseline by hand.
- Standards applied:
  - SPEC.md §6, §8 and §10, and IMPLEMENTATION_PLAN.md (§11 non-goals).
  - edx-platform conventions at `83d5f8ad`: OEP-30 `.pii_annotations.yml`, retirement signals, pylint suppression spelling, and `gettext_noop` for tab titles.
- Tooling: the repo has no linter stage, so I did not skip any style finding on the grounds that tooling enforces it.

## Commits BASE_SHA..HEAD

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

## Re-check of round-1 findings (against code at HEAD)

| id | sev | round-1 class | status now | verification |
|---|---|---|---|---|
| ST-1 | major | REQUIRED-FIX | resolved | The README storage note now says that account retirement keeps the user row (`README.md:129`). The "Known limitations" section (`README.md:141`) names `USER_RETIRE_LMS_MISC` and gives a manual deletion command. `Message` cascades from `Conversation` (`models.py:45`). The retirement receiver is recorded as a non-goal in `IMPLEMENTATION_PLAN.md:381`. The README text is pinned by `tests/test_readme.py:224`. |
| ST-2 | minor | REQUIRED-FIX | resolved | `models.py:16`: `.. no_pii:`. `models.py:36-38`: `.. pii:`, `.. pii_types: other`, `.. pii_retirement: retained`. These are valid choices in edx-platform `.pii_annotations.yml`, and the same pairing is used in edx-platform at `survey/models.py:174` and `user_api/models.py:180`. Covered by `tests/test_models.py`. |
| ST-3 | minor | JUDGMENT | partly fixed, justified | The wording is now "at most 4000" (`errors.py:21`). The import-cycle claim holds: `errors` is imported by `conversations` and `providers`. Boundary tests use independent literals (`test_http_ask.py:198,204`), so a limit and its message cannot drift apart silently. I accept the justification. |
| ST-4 | minor | JUDGMENT | fixed | `access._require_authenticated` (`access.py:67-69`) is now the single check, called at `access.py:39,60`. |
| ST-5 | minor | JUDGMENT | justified | I checked the claim with grep: all 16 `ERRORS` codes appear by name in `tests/`. I accept the justification. |
| ST-6 | minor | JUDGMENT | justified | `ask` (`conversations.py:69-99`) is about 30 lines of body. It reads the epoch and checks it in the same function, and its helpers are already extracted. I accept the justification. |
| ST-7 | minor | JUDGMENT | fixed | `views.py` no longer imports `models` (`views.py:13-16,28`). |
| ST-8 | minor | JUDGMENT | justified | The filter is gated by a ContextVar (`providers.py:28-49`), so it only affects records logged during this module's own gateway calls. The cited test exists (`test_http_provider_failures.py:279`). I accept the justification. |
| ST-9 | minor | JUDGMENT | fixed | The data attribute and `maxlength` are gone from `assistant.html:2-7,35-37` and from the context in `fragments.py:34-40`. |
| ST-10 | minor | JUDGMENT | justified | Translations are listed as a non-goal (`IMPLEMENTATION_PLAN.md:381`) and documented in the README (`README.md:143`). The tab title uses the edx `gettext_noop` convention (`tabs.py:17`). I accept the justification. |
| ST-11 | minor | JUDGMENT | fixed | `access.py:15-20` now has a single import. All three broad excepts use the pylint spelling (`providers.py:75,84`, `course_overview.py:69`). `_is_flagged` has a single `except`. |
| ST-12 | minor | JUDGMENT | justified | The test helpers differ in signature and defaults across modules (for example `add_course` and `ask` variants), and the shared infrastructure already lives in `conftest.py` and `fake_*.py`. I accept the justification. |

## New findings (round-1 fix diff `87e518f..67bef51` + full HEAD tree)

None at finding level. I made two observations. Neither is graded and neither blocks the gate:

- `conversations.py:82,99` use `USER_ROLE`/`ASSISTANT_ROLE`, while `conversations.py:96-97` write `Message.USER`/`Message.ASSISTANT`. Both are the same value. The split is defensible: persistence writes use the model constants, and the application interface uses its own aliases.
- `assistant.js:82-276`: `initAssistant` is a long function. It is the standard ES5 closure-per-root module pattern, with small named inner functions, so I did not count it as Long Function.

## Verdict

- REQUIRED-FIX remaining: 0. ST-1 and ST-2 are resolved and covered by tests.
- JUDGMENT: 4 fixed (ST-4, 7, 9, 11) and 6 kept. Each kept item has a concrete justification in `REVIEW.md` "Round 1 dispositions", and I confirmed each one against the code or tests: ST-3, 5, 6, 8, 10, 12.

GATE: PASS

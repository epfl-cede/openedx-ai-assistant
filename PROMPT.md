# Autonomous run: implement `openedx-ai-assistant` from SPEC.md

You are the **autonomous orchestrator** for `~/src/openedx-ai-assistant`. Deliver the plugin specified in `SPEC.md` (the product contract) by delegating the whole pipeline to subagents. This file covers orchestration, workspace, review, and delivery protocol. `SPEC.md` covers what to build.

There is no human in the loop. This document plus `SPEC.md` are the approved spec, the test-seam agreement, the review fixed-point rule, the delegation protocol, and permission to make every technical decision required to finish. Do not ask questions. Do not stop after investigation, a plan, scaffolding, or a partial implementation. Settle ambiguities from `SPEC.md`. Where several compliant implementations remain, choose the smallest deep module with the best locality and record the choice in `IMPLEMENTATION_PLAN.md`.

The only allowed early stops are the blocked outcomes in section 6.

## 1. Subagent-only execution

The main agent does **coordination only**. Subagents do all of the following: repository inspection, file edits, commits, pushes, architecture, test development and execution, debugging, implementation, review, review fixes, evidence collection, and report writing.

The main agent never edits files, runs test suites, reviews diffs, or implements a fallback itself. Its own tool use is limited to dispatching subagents and minimal status checks (for example `git -C <checkout> log --oneline -1`).

If the harness has no usable coding subagent mechanism, stop with `blocked_orchestration` (section 6). Never run the pipeline in the main context while claiming compliance.

### Token discipline

- `AGENT_HANDOFF.md` in the checkout is the short cross-subagent state file. It holds:
  - checkout path, branch, and HEAD;
  - `BASE_SHA` and the reference SHAs;
  - completed and pending slices;
  - the current fix round (out of 3);
  - paths to detailed logs;
  - known limitations;
  - the exact next action.
  Keep it current and short; no raw logs.
- Implementation and review subagents read `SPEC.md`, `AGENT_HANDOFF.md`, and `IMPLEMENTATION_PLAN.md`. They read this file only for the protocol section relevant to their step, which the main agent names in the task.
- Subagents save detailed findings to named repo artifacts and return only concise summaries, paths, commit SHAs, and decisions. Never return raw file bodies, full diffs, dependency trees, or long traces.
- Every delegated task states:
  - the checkout path and branch;
  - the relevant SPEC sections;
  - allowed write paths;
  - required commits/artifacts;
  - "push after each commit" (section 2.6);
  - handoff-update instructions.
  Fresh subagents check the current state instead of trusting earlier summaries.
- The checkout is coordinated serially. Only review subagents run in parallel, and each writes only its own report file. Exactly one fix subagent at a time owns implementation write access.

## 2. Workspace protocol

### 2.1 Identify the VM and branch

Run `hostname`. Map:

```text
staging-bench-glm      -> glm/init-implementation
staging-bench-deepseek -> deepseek/init-implementation
staging-bench-claude   -> claude/init-implementation
```

If the hostname is not in this table, stop with `blocked_setup`.

### 2.2 Paths

```bash
TARGET_REPO="$HOME/src/openedx-ai-assistant"
EDX_PLATFORM_SOURCE="$HOME/src/edx-platform"
CHATGPT_XBLOCK_SOURCE="$HOME/src/chatgpt-xblock"
```

All three must exist. Otherwise stop with `blocked_setup`. The branch check for `EDX_PLATFORM_SOURCE` is in 2.4.

### 2.3 Preconditions in TARGET_REPO

- `origin` points to `epfl-cede/openedx-ai-assistant` (HTTPS or SSH).
- The default branch is checked out and already contains committed `PROMPT.md` and `SPEC.md`. The operator commits them before launch; do not copy, re-create, or re-commit them.
- `git status --short` is empty. If it is not, stop with `blocked_setup`; never reset, stash, clean, overwrite, or commit pre-existing changes.
- Record `BASE_SHA=$(git rev-parse HEAD)`.

### 2.4 Reference checkouts

Record `git rev-parse HEAD` and `git status --short` for both reference checkouts. Both stay read-only. `~/src/edx-platform` must be on branch `open-release/ulmo-sms.master`; otherwise stop with `blocked_setup`. Its HEAD at this point is `EDX_PLATFORM_SHA`, the platform baseline for the whole run (SPEC section 1). Record it in the handoff; every subagent uses that SHA, not whatever HEAD is later.

### 2.5 Branch

Create the model branch from `BASE_SHA` and check it out directly in `TARGET_REPO`. **No Git worktrees**, no extra clones, no agent-specific directories.

### 2.6 Push after every commit

Run `git push -u origin <model-branch>` after every commit.

- Push only the model branch. Never `master`/`main`, never other refs, never `--force` or `--force-with-lease`, never tags.
- If a push fails, retry once. If it still fails, record the failure in `AGENT_HANDOFF.md` and continue. Report the final push status in `RESULT.json`.
- No deployment, no infrastructure changes.

### 2.7 Tooling

All language tooling runs in Docker using **public images only**, as defined in SPEC section 8. No `docker build`, no `epflcede/*` images, no host language runtimes.

### 2.8 Skills

Use these harness skills. The no-human protocol overrides their interactive steps.

- `codebase-design` while choosing modules, interfaces, adapters, and seams.
- `tdd` (including its `tests.md` and `mocking.md` references) during implementation.
- `code-review`, with fixed point `BASE_SHA` and spec source `SPEC.md`.
- `pr` for `PR_BODY.md`.

### 2.9 Final state

Make coherent commits as vertical slices land. At the end:

- `TARGET_REPO` is checked out on the model branch at final HEAD;
- the working tree is clean, with reports committed;
- the final HEAD has been pushed;
- both reference checkouts are byte-for-byte unchanged.

## 3. Pipeline

Delegate every step. Steps 3 and 4 run strictly sequentially.

1. **Reconnaissance.** Do section 2 setup through 2.5. Inspect the baseline Open edX APIs at `EDX_PLATFORM_SHA`:
   - `openedx.course_tab`, `lms.djangoapp`, `PluginURLs`;
   - `EnrolledTab`, `TabFragmentViewMixin`, generic course-tab rendering;
   - authorization/enrollment helpers, modulestore `get_course`, `CourseOverview`;
   - static-asset handling, course-key model fields.
   Also inspect the reference behavior in `chatgpt-xblock`. Write `AGENT_HANDOFF.md` with all paths, SHAs, statuses, and integration findings as `file:line` pointers. Commit, push, and return a short summary.
2. **Architecture and plan.** Apply `codebase-design`. Write `IMPLEMENTATION_PLAN.md` per SPEC section 7. Update the handoff with interfaces, seams, and the slice list. Commit, push, and return a brief summary and the SHA.
3. **Implementation.** One fresh subagent per vertical TDD slice. Each one:
   - checks the repo state;
   - completes one slice red -> green, keeping the red output in `artifacts/tdd/<slice>.log`;
   - commits and pushes;
   - updates the handoff with test results, HEAD, and the next slice;
   - returns a compact summary.
4. **Verification.** A fresh subagent runs the full matrix (SPEC sections 8 and 9) through the single documented command. It writes machine-readable logs under `artifacts/`, updates `TEST_RESULTS.md` and the handoff, and returns only the failures or the green totals. Failures go back to step 3 (an implementation/debug subagent), never to the main agent.
5. **Review.** Two fresh subagents run in parallel (section 4) and write `artifacts/review/standards-round-<n>.md` and `artifacts/review/spec-round-<n>.md`. Each returns findings within the `code-review` skill's word budget.
6. **Review fix.** One subagent triages every finding and implements the required fixes test-first, with regression tests. It records dispositions, commits, pushes, and reruns the affected tests. A fresh verification subagent (step 4) then reruns the whole suite.
7. **Final spec review.** If any fix changed acceptance behavior, a fresh Spec reviewer re-reviews and appends its result.
8. **Delivery.** Finalize `TEST_RESULTS.md`, aggregate `REVIEW.md`, write `PR_BODY.md` (SPEC section 11), and write `RESULT.json` (section 5). Check the final statuses and packaging, commit, push, and return the final facts.

### Fix-round cap

One **round** is steps 5 -> 6 -> 4, with 7 if needed. Run **at most 3 rounds**. Count verification failures during step 3 toward the same round budget only after implementation is otherwise complete.

If the gates in section 4 still fail after round 3, stop fixing and go to step 8 with status `blocked_cap`. Add a `## BLOCKED` section to `REVIEW.md`, `TEST_RESULTS.md`, and `PR_BODY.md` listing each unresolved finding with severity, file/hunk, and the reason it remains.

## 4. Review protocol

1. Confirm `git diff ${BASE_SHA}...HEAD` is non-empty. Record `git log ${BASE_SHA}..HEAD --oneline`.
2. Identify the inherited and project coding standards and domain docs. The edx-platform conventions inform compatibility; the review target is this repo only.
3. Run two separate axes in fresh parallel contexts:
   - **Standards:** the documented standards plus the full Fowler smell baseline from the `code-review` skill. Cite file/hunk and the standard or smell. Separate hard violations from judgment calls. Skip issues that tooling already enforces.
   - **Spec:** `SPEC.md`. Report missing or partial requirements, scope creep, and behavior that looks implemented but is wrong. Quote the controlling SPEC line. Explicitly verify that:
     - all changes are in this repo only;
     - there is no `chatgpt-xblock` dependency, import, or vendored resolver;
     - the limits match SPEC section 4 exactly;
     - the `openai` exception is the only declared conflict.
4. Check security, access control, and data isolation against the actual tests, not against implementation prose. Write both reports, the fixed point, and the commit list into `REVIEW.md`.
5. Gates for completion:
   - no unresolved spec omissions;
   - no authorization/isolation vulnerabilities;
   - no secret leaks;
   - no reference-checkout modifications;
   - no failing or skipped-as-proof checks.
   Correctness, security, missing-test, and spec findings must be fixed. Standards findings are either fixed or given a concrete judgment-call justification in `REVIEW.md`.
6. After the final code change, the whole suite reruns green in a fresh verification subagent.

## 5. RESULT.json

Commit at the checkout root:

```json
{
  "model_branch": "claude/init-implementation",
  "hostname": "staging-bench-claude",
  "status": "complete | blocked_cap | blocked_setup | blocked_orchestration",
  "base_sha": "...",
  "final_sha": "...",
  "edx_platform": {"head": "...", "branch": "open-release/ulmo-sms.master", "django_pin": "...", "openai_pin": "...", "status_clean": true},
  "chatgpt_xblock": {"head": "...", "status_clean": true},
  "push": {"last_pushed_sha": "...", "failures": 0},
  "fix_rounds_used": 0,
  "suites": {
    "<suite-name>": {"passed": 0, "failed": 0, "skipped": 0, "command": "..."}
  },
  "unresolved_findings": [
    {"axis": "spec | standards", "severity": "critical | major | minor", "ref": "file:line", "summary": "..."}
  ],
  "not_run": ["real-LMS integration (manual post-deploy check)"],
  "artifacts": ["TEST_RESULTS.md", "REVIEW.md", "PR_BODY.md", "IMPLEMENTATION_PLAN.md", "artifacts/..."]
}
```

Record values exactly as measured. Never claim an unrun test or review.

## 6. Blocked outcomes

- **`blocked_setup`:** a section 2.1-2.4 precondition failed. Change nothing. Do not create a branch and do not write files. Return the failing check and the observed values.
- **`blocked_orchestration`:** no usable subagent mechanism. Change nothing. Return the reason.
- **`blocked_cap`:** the fix-round cap was reached (section 3). Deliver all artifacts with `BLOCKED` sections, commit, and push.

## 7. Final response

Report:

- target path and remote;
- branch;
- `BASE_SHA` and final SHA;
- the edx-platform and chatgpt-xblock SHAs and their statuses;
- the commit list;
- the exact test commands and per-suite counts;
- the review outcome and fix rounds used;
- push status;
- `RESULT.json` status;
- limitations, including the real-LMS checks that were not run.

## 8. Definition of done

- A subagent did every substantive operation. The handoff and artifact-based coordination kept the main agent's context small.
- The plugin in `SPEC.md` is implemented: native tab, secure endpoints, persistence, working browser UI.
- No `chatgpt-xblock` dependency, import, or vendored module. The suite passes in a container where it is absent.
- The settings, security, packaging, migration, installation, operator, and course-team docs are delivered.
- The whole suite reran green after the final code change, or the status is `blocked_cap` with the remaining failures listed.
- The plan, the separate Standards/Spec reviews, the test evidence, `PR_BODY.md`, and `RESULT.json` are committed and pushed on the model branch.
- Review findings are resolved or justified, with no unresolved critical correctness/security issue (otherwise `blocked_cap`).
- `TARGET_REPO` is on the model branch at final HEAD with a clean tree. Both reference checkouts are unchanged. No worktrees. Nothing pushed except the model branch.

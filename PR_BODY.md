## Summary

This independent Python 3.11 distribution adds an Open edX **AI Assistant** course tab without modifying either read-only reference checkout or requiring `chatgpt-xblock`. The smallest useful request path is:

```text
openedx.course_tab / lms.djangoapp entry points
  -> tabs.py + fragments.py (native generic LMS tab)
  -> urls.py + views.py (authorized history / ask / reset)
  -> conversations.py (bounded persistent conversations)
  -> configuration.py + lms.py (course-only settings and LMS adapters)
  -> providers.py (moderated OpenAI-compatible gateway)
```

The package ships its migration, accessible legacy-LMS template, JS/CSS and sanitizer assets. Course teams configure only Studio Advanced Settings; no unit, XBlock runtime, MFE rebuild, external application, or iframe is involved. `chatgpt-xblock` remains optional, independent, and unchanged.

## Evidence

- **Before:** the base repository had no assistant package, native tab, conversation persistence, endpoints, browser UI, or tests. Review also reproduced native menu omission as `['courseware']` rather than `['courseware', 'ai_assistant']` before the final dynamic-tab fix.
  **After:** fresh post-fix canonical `make test` passed **165/165 pytest tests, 0 failed, 0 skipped**: 4 distribution/full-baseline tests, 156 application/security/tab/signature/migration tests, and 5 Chromium DOM/legacy tests. Separate fresh wheel and sdist install smokes passed **2/2**, with `chatgptxblock` absent. The installed-entry-point regression executes the pinned LMS dynamic collector/menu definitions and proves one generic-route tab without persisting `course.tabs`. Screenshot: `artifacts/assistant.png`; exact evidence: `artifacts/verification/review-round-2-matrix.{log,json}` and `TEST_RESULTS.md`.
- Both review axes reached final **PASS** after **2 fix rounds**. All findings are dispositioned in `REVIEW.md`; no finding remains unresolved. Fresh final Spec re-review is preserved in `artifacts/review/spec-round-2.md`.
- The complete pinned `requirements/edx/base.txt` check proves `openai==0.28.1` is the only conflict and resolves after replacing only that argument with `openai>=1,<3`. Django remains `5.2.11`; the verified resolved OpenAI version was `2.54.0`.

## Merge Danger

**Door:** two-way application deployment with an additive, reversible migration, but operationally risky because the required **process-wide OpenAI upgrade is not isolated to this plugin**. Assess all LMS Python consumers before upgrading from `openai==0.28.1` to `openai>=1,<3`; coexistence with legacy 0.28.1 API consumers is not guaranteed. Migration `0001_initial` creates only conversation/message tables, constraints, and indexes. Code rollback may leave those unused tables in place; reversing to `zero` deletes conversation data and must be done only after stopping dependent releases and taking a backup. Dependency rollback is separate from application rollback.

**Blast Radius:** configured course tabs, the new per-user/per-course conversation tables, package-owned same-course endpoints, static assets, and outbound moderation/completion traffic. Provider credentials stay server-side. All page/API paths enforce authenticated enrollment or staff access plus course configuration and CSRF where applicable. Limits are 30-second timeout, zero retries, 1–4000-character questions, 16000-character stored replies, last-50 stored messages, last-20 provider-history messages, 1–4000 tokens, 4000-character context, and 2500-character/30-chapter/12-subsection public overview bounds.

**Deployment and migration:** install the wheel in the LMS Python 3.11 environment and explicitly install `openai>=1,<3`; allow normal plugin discovery, run `python manage.py lms migrate openedx_ai_assistant`, collect static assets, and restart LMS. No `chatgpt-xblock` installation is required.

**Configuration for menu visibility:** in course Advanced Settings provide `ai_assistant.base_url` (nonblank HTTP/HTTPS URL with host) and `model_name` (nonblank). Optional values are `api_key` (default empty; placeholder treated as empty), `max_tokens` (default 500), `context_text`, and `include_course_overview` (default true). The tab appears only for authenticated enrolled learners or course staff/instructors with complete, valid configuration. Public-course visibility alone grants no access.

**Security and operations:** moderation precedes completion; only a disabled moderation endpoint's 403 fails open. Provider failures return stable redacted errors and do not fabricate history. User text stays plain text and assistant Markdown is sanitized. Operators must provide appropriate gateway TLS/networking, monitoring, backups, privacy/retention policy, and preferably infrastructure-level rate limiting; no rate-limiting subsystem is included.

**Limitations:** no live Ulmo LMS, real-provider, deployment/migration/restart/static, native-shell styling, or rollback exercise was run. Those are manual post-deploy checks. Automated LMS checks use source-verified adapters/fakes and SQLite; browser HTTP and provider SDK/network boundaries are mocked. Playwright runs in the public image's Python 3.12 solely for DOM coverage; product/build/install checks use Python 3.11. The `pr` skill was unavailable in the accessible configured paths, so this document follows SPEC section 11 directly. Delivery metadata is committed after the final verified implementation HEAD `306e63cefb2c94d22648c24b3fdc4c486f976e14`; that metadata-only descendant does not represent another code or test change.

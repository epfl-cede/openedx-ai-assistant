# edx-platform baseline fixtures

Read-only source captured from `~/src/edx-platform` at
`EDX_PLATFORM_SHA=83d5f8ad8406100c592860326a9b41d0d1ab5933` (branch
`open-release/ulmo-sms.master`), recorded in `SHA`.

These files are used **only** by `tests/test_lms_signatures.py` to parse the
pinned baseline and verify that the fake edx-platform modules in
`tests/fake_lms.py` have exactly the signatures `openedx_ai_assistant.lms`
relies on. They are never placed on `sys.path` for application imports and are
never used for test discovery.

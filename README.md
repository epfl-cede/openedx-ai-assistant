# openedx-ai-assistant

Open edX LMS plugin that adds an **AI Assistant** course tab with per-user, per-course chat backed by an OpenAI-compatible gateway. It is configured through the course's Advanced Settings (`other_course_settings["ai_assistant"]`). It does not depend on `chatgpt-xblock`.

Status: not implemented yet. This repository currently holds the benchmark task definition.

- `SPEC.md`: product contract (behavior, configuration, limits, tests, security).
- `PROMPT.md`: entry point for autonomous model runs (orchestration, workspace, review, delivery).

Each model implements the spec on its own branch: `glm/init-implementation`, `deepseek/init-implementation`, `claude/init-implementation`.

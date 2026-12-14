"""Resolve and validate the course-owned AI Assistant settings."""

import logging
from dataclasses import dataclass
from enum import Enum
from urllib.parse import urlsplit

from openedx_ai_assistant import lms

DEFAULT_MAX_TOKENS = 500
DEFAULT_CONTEXT_TEXT = (
    "You are a helpful teaching assistant. Provide concise, factual answers."
)
PLACEHOLDER_API_KEY = "your-openai-api-key-here"

logger = logging.getLogger(__name__)


class ConfigStatus(str, Enum):
    CONFIGURED = "configured"
    INCOMPLETE = "incomplete"
    MALFORMED = "malformed"


@dataclass(frozen=True)
class CourseConfig:
    base_url: str
    model_name: str
    api_key: str = ""
    max_tokens: int = DEFAULT_MAX_TOKENS
    context_text: str = DEFAULT_CONTEXT_TEXT
    include_course_overview: bool = True
    staff_only: bool = True


@dataclass(frozen=True)
class ConfigResult:
    status: ConfigStatus
    config: CourseConfig | None = None
    field: str | None = None


def _error(course_key, status, field=None):
    if status is ConfigStatus.MALFORMED:
        logger.warning(
            "Malformed ai_assistant Advanced Setting for course %s: field %s",
            course_key,
            field,
        )
    return ConfigResult(status=status, field=field)


def user_can_access(config, user, course):
    """Apply the configured rollout policy after normal course authorization."""
    return not config.staff_only or lms.is_staff_or_course_team(user, course)


def _valid_http_url(value):
    try:
        parsed = urlsplit(value)
        return parsed.scheme in {"http", "https"} and parsed.hostname is not None
    except ValueError:
        return False


def resolve_course_config(course_key):
    """Return validated Advanced Settings without consulting unit settings."""
    block = lms.get_course_block(course_key)
    settings = getattr(block, "other_course_settings", None)
    if not isinstance(settings, dict):
        return _error(course_key, ConfigStatus.INCOMPLETE)
    section = settings.get("ai_assistant")
    if not isinstance(section, dict):
        return _error(course_key, ConfigStatus.INCOMPLETE)

    strings = {}
    for field in ("base_url", "model_name"):
        if field not in section:
            return _error(course_key, ConfigStatus.INCOMPLETE, field)
        value = section[field]
        if not isinstance(value, str):
            return _error(course_key, ConfigStatus.MALFORMED, field)
        if not value.strip():
            return _error(course_key, ConfigStatus.INCOMPLETE, field)
        strings[field] = value.strip()

    if not _valid_http_url(strings["base_url"]):
        return _error(course_key, ConfigStatus.MALFORMED, "base_url")

    api_key = section.get("api_key", "")
    if not isinstance(api_key, str):
        return _error(course_key, ConfigStatus.MALFORMED, "api_key")
    api_key = api_key.strip()
    if api_key == PLACEHOLDER_API_KEY:
        api_key = ""

    max_tokens = section.get("max_tokens", DEFAULT_MAX_TOKENS)
    if (
        not isinstance(max_tokens, int)
        or isinstance(max_tokens, bool)
        or not 1 <= max_tokens <= 4000
    ):
        return _error(course_key, ConfigStatus.MALFORMED, "max_tokens")

    context_text = section.get("context_text", DEFAULT_CONTEXT_TEXT)
    if not isinstance(context_text, str):
        return _error(course_key, ConfigStatus.MALFORMED, "context_text")
    context_text = context_text.strip()
    if len(context_text) > 4000:
        return _error(course_key, ConfigStatus.MALFORMED, "context_text")

    include_course_overview = section.get("include_course_overview", True)
    if not isinstance(include_course_overview, bool):
        return _error(course_key, ConfigStatus.MALFORMED, "include_course_overview")

    staff_only = section.get("staff_only", True)
    if not isinstance(staff_only, bool):
        return _error(course_key, ConfigStatus.MALFORMED, "staff_only")

    return ConfigResult(
        status=ConfigStatus.CONFIGURED,
        config=CourseConfig(
            base_url=strings["base_url"],
            model_name=strings["model_name"],
            api_key=api_key,
            max_tokens=max_tokens,
            context_text=context_text,
            include_course_overview=include_course_overview,
            staff_only=staff_only,
        ),
    )

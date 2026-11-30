"""Course configuration for the AI Assistant: ``other_course_settings["ai_assistant"]``.

Pure module (no Django, no LMS import): it validates the value of the course
block's ``other_course_settings`` field and is the only reader of that section.
There is no fallback to SiteConfiguration, Django settings, environment
variables, or a public provider.
"""

from dataclasses import dataclass, field
from urllib.parse import urlsplit

SETTINGS_KEY = "ai_assistant"
# Studio placeholder used by chatgpt-xblock's api_key field; counts as no key.
PLACEHOLDER_API_KEY = "your-openai-api-key-here"

DEFAULT_MAX_TOKENS = 500
MAX_TOKENS_LIMIT = 4000
DEFAULT_CONTEXT_TEXT = (
    "You are a helpful teaching assistant. Provide concise, factual answers."
)
CONTEXT_TEXT_MAX_LENGTH = 4000
DEFAULT_INCLUDE_COURSE_OVERVIEW = True

INCOMPLETE = "incomplete"
MALFORMED = "malformed"


@dataclass(frozen=True)
class AssistantConfig:
    """Validated course configuration. ``api_key`` is ``""`` when not set."""

    base_url: str
    model_name: str
    api_key: str = field(repr=False)
    max_tokens: int
    context_text: str
    include_course_overview: bool


class ConfigurationError(Exception):
    """The course's ``ai_assistant`` section is unusable.

    ``kind`` is ``"incomplete"`` (section or required key missing/blank) or
    ``"malformed"`` (wrong type or out-of-range value). ``field`` names the
    offending key; the offending value is never included.
    """

    def __init__(self, kind, field_name):
        super().__init__(f"{kind} ai_assistant course setting: {field_name}")
        self.kind = kind
        self.field = field_name


def parse_assistant_settings(other_course_settings):
    """Return the validated ``AssistantConfig`` or raise ``ConfigurationError``."""
    if not isinstance(other_course_settings, dict):
        raise ConfigurationError(INCOMPLETE, SETTINGS_KEY)
    section = other_course_settings.get(SETTINGS_KEY)
    if not isinstance(section, dict):
        raise ConfigurationError(INCOMPLETE, SETTINGS_KEY)

    base_url = _required_string(section, "base_url")
    model_name = _required_string(section, "model_name")
    if not _is_http_url_with_host(base_url):
        raise ConfigurationError(MALFORMED, "base_url")

    api_key = _optional_string(section, "api_key")
    if api_key == PLACEHOLDER_API_KEY:
        api_key = ""

    max_tokens = section.get("max_tokens")
    if max_tokens is None:
        max_tokens = DEFAULT_MAX_TOKENS
    elif (
        isinstance(max_tokens, bool)
        or not isinstance(max_tokens, int)
        or not 1 <= max_tokens <= MAX_TOKENS_LIMIT
    ):
        raise ConfigurationError(MALFORMED, "max_tokens")

    context_text = _optional_string(section, "context_text") or DEFAULT_CONTEXT_TEXT
    if len(context_text) > CONTEXT_TEXT_MAX_LENGTH:
        raise ConfigurationError(MALFORMED, "context_text")

    include_course_overview = section.get("include_course_overview")
    if include_course_overview is None:
        include_course_overview = DEFAULT_INCLUDE_COURSE_OVERVIEW
    elif not isinstance(include_course_overview, bool):
        raise ConfigurationError(MALFORMED, "include_course_overview")

    return AssistantConfig(
        base_url=base_url,
        model_name=model_name,
        api_key=api_key,
        max_tokens=max_tokens,
        context_text=context_text,
        include_course_overview=include_course_overview,
    )


def _required_string(section, key):
    value = _optional_string(section, key)
    if not value:
        raise ConfigurationError(INCOMPLETE, key)
    return value


def _optional_string(section, key):
    """Stripped string value; ``""`` when the key is missing or null."""
    value = section.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ConfigurationError(MALFORMED, key)
    return value.strip()


def _is_http_url_with_host(url):
    try:
        parts = urlsplit(url)
        hostname = parts.hostname
    except ValueError:
        return False
    return parts.scheme.lower() in {"http", "https"} and bool(hostname)

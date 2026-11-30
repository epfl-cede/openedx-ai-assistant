"""Course Advanced Settings validation.

The tab reads only ``other_course_settings["ai_assistant"]`` (SPEC section 3).
This module owns the pure validation of that section: no LMS I/O, no
SiteConfiguration / Django-settings / environment-variable / public-OpenAI
fallback. ``resolve()`` (the course-block fetch) is a later slice.

Rules (SPEC section 3 / plan section 3), enforced exactly:

- ``base_url``: required string, nonblank after strip, ``http``/``https`` with
  a host.
- ``model_name``: required string, nonblank after strip.
- ``api_key``: optional string, default ``""``; the placeholder
  ``your-openai-api-key-here`` counts as empty and is never sent.
- ``max_tokens``: optional integer (booleans rejected), default ``500``, range
  ``1..4000``.
- ``context_text``: optional string, default teaching-assistant prompt, at most
  4000 characters after strip.
- ``include_course_overview``: optional boolean, default ``true``.

Unknown keys are ignored. Values are never clamped and types are never coerced
(``"500"`` is not ``500``, ``1`` is not ``true``, booleans are not integers).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

PLACEHOLDER_API_KEY = "your-openai-api-key-here"
DEFAULT_API_KEY = ""
DEFAULT_MAX_TOKENS = 500
MIN_MAX_TOKENS = 1
MAX_MAX_TOKENS = 4000
DEFAULT_CONTEXT_TEXT = (
    "You are a helpful teaching assistant. Provide concise, factual answers."
)
MAX_CONTEXT_TEXT_LENGTH = 4000
DEFAULT_INCLUDE_COURSE_OVERVIEW = True

__all__ = [
    "Configuration",
    "IncompleteConfiguration",
    "MalformedConfiguration",
    "validate_ai_assistant",
]


class IncompleteConfiguration(Exception):
    """The ``ai_assistant`` section is missing a required usable setting.

    The tab is not enabled and the endpoints return a learner-safe
    "not configured" error.
    """


class MalformedConfiguration(Exception):
    """A present ``ai_assistant`` value has the wrong type or is out of range.

    The tab is not enabled and the endpoints return a learner-safe error. The
    value is never clamped or coerced.
    """


@dataclass(frozen=True, slots=True)
class Configuration:
    """Validated, normalized ``ai_assistant`` settings value object."""

    base_url: str
    model_name: str
    api_key: str
    max_tokens: int
    context_text: str
    include_course_overview: bool


def _required_nonblank_string(raw: dict[str, Any], key: str) -> str:
    if key not in raw:
        raise IncompleteConfiguration(f"{key!r} is required")
    value = raw[key]
    if not isinstance(value, str):
        raise MalformedConfiguration(f"{key!r} must be a string")
    stripped = value.strip()
    if not stripped:
        raise IncompleteConfiguration(f"{key!r} must not be blank")
    return stripped


def _is_http_url_with_host(value: str) -> bool:
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _api_key(raw: dict[str, Any]) -> str:
    if "api_key" not in raw:
        return DEFAULT_API_KEY
    value = raw["api_key"]
    if not isinstance(value, str):
        raise MalformedConfiguration("'api_key' must be a string")
    if value.strip() == PLACEHOLDER_API_KEY:
        return DEFAULT_API_KEY
    return value


def _max_tokens(raw: dict[str, Any]) -> int:
    if "max_tokens" not in raw:
        return DEFAULT_MAX_TOKENS
    value = raw["max_tokens"]
    # ``bool`` is a subclass of ``int``; reject it explicitly.
    if isinstance(value, bool) or not isinstance(value, int):
        raise MalformedConfiguration(
            "'max_tokens' must be an integer (booleans are not integers)"
        )
    if not MIN_MAX_TOKENS <= value <= MAX_MAX_TOKENS:
        raise MalformedConfiguration(
            f"'max_tokens' must be in {MIN_MAX_TOKENS}..{MAX_MAX_TOKENS}"
        )
    return value


def _context_text(raw: dict[str, Any]) -> str:
    if "context_text" not in raw:
        return DEFAULT_CONTEXT_TEXT
    value = raw["context_text"]
    if not isinstance(value, str):
        raise MalformedConfiguration("'context_text' must be a string")
    stripped = value.strip()
    if len(stripped) > MAX_CONTEXT_TEXT_LENGTH:
        raise MalformedConfiguration(
            f"'context_text' must be at most {MAX_CONTEXT_TEXT_LENGTH} "
            "characters after strip"
        )
    return stripped


def _include_course_overview(raw: dict[str, Any]) -> bool:
    if "include_course_overview" not in raw:
        return DEFAULT_INCLUDE_COURSE_OVERVIEW
    value = raw["include_course_overview"]
    if type(value) is not bool:
        raise MalformedConfiguration(
            "'include_course_overview' must be a boolean"
        )
    return value


def validate_ai_assistant(raw: Any) -> Configuration:
    """Validate the ``ai_assistant`` section and return a value object.

    ``raw`` is ``other_course_settings["ai_assistant"]`` (or ``None``). Raises
    :class:`IncompleteConfiguration` when the section or a required key is
    missing/blank, and :class:`MalformedConfiguration` when a present value
    has the wrong type or is out of range.
    """
    if not isinstance(raw, dict):
        raise IncompleteConfiguration(
            "the 'ai_assistant' section must be a JSON object"
        )

    base_url = _required_nonblank_string(raw, "base_url")
    if not _is_http_url_with_host(base_url):
        raise MalformedConfiguration(
            "'base_url' must be an http/https URL with a host"
        )

    model_name = _required_nonblank_string(raw, "model_name")

    return Configuration(
        base_url=base_url,
        model_name=model_name,
        api_key=_api_key(raw),
        max_tokens=_max_tokens(raw),
        context_text=_context_text(raw),
        include_course_overview=_include_course_overview(raw),
    )

"""The AI gateway adapter: the only module that talks to the ``openai`` SDK.

The gateway URL, model and key come only from the course's validated
``AssistantConfig``; nothing from the request reaches the client. Every
gateway failure becomes an ``AssistantError`` with a fixed code; SDK exception
text (which can embed the URL or the gateway's response body) is dropped.
"""

import contextlib
import contextvars
import logging

import openai
from openai import OpenAI

from openedx_ai_assistant.errors import AssistantError

# Key sent when the course sets none: gateways that authenticate by network
# route accept the conventional sentinel (reference XBlock behaviour); the SDK
# refuses an empty key.
EMPTY_API_KEY = "EMPTY"
REQUEST_TIMEOUT_SECONDS = 30.0
TEMPERATURE = 0.5
# Statuses meaning the gateway has no usable /moderations endpoint (the
# reference's gateway answers 403): the question is completed unmoderated.
MODERATION_DISABLED_STATUSES = frozenset({403, 404, 405, 501})

_gateway_call_in_progress = contextvars.ContextVar(
    "openedx_ai_assistant_gateway_call_in_progress", default=False
)


class _GatewayRequestLogFilter(logging.Filter):
    """Drops httpx's per-request INFO line (it names the gateway URL) for this module's calls only."""

    def filter(self, record):
        return not _gateway_call_in_progress.get()


logging.getLogger("httpx").addFilter(_GatewayRequestLogFilter())


@contextlib.contextmanager
def _gateway_call():
    token = _gateway_call_in_progress.set(True)
    try:
        yield
    finally:
        _gateway_call_in_progress.reset(token)


def reply(config, messages):
    """The gateway's answer to ``messages`` (role/content dicts), stripped.

    The last message (the learner's new question) is moderated first, then
    the whole conversation is completed. One attempt per request, 30 s each.
    Raises ``AssistantError``: ``content_flagged`` or a ``provider_*`` code.
    """
    client = OpenAI(
        api_key=config.api_key or EMPTY_API_KEY,
        base_url=config.base_url,
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=0,
    )
    with _gateway_call():
        if _is_flagged(client, messages[-1]["content"]):
            raise AssistantError("content_flagged")
        try:
            completion = client.chat.completions.create(
                model=config.model_name,
                messages=messages,
                max_tokens=config.max_tokens,
                temperature=TEMPERATURE,
            )
        except Exception as error:  # pylint: disable=broad-except
            # Every SDK failure maps to a fixed code.
            raise AssistantError(_failure_code(error)) from None
    return _answer_text(completion)


def _is_flagged(client, text):
    try:
        moderation = client.moderations.create(input=text)
    except Exception as error:  # pylint: disable=broad-except
        if isinstance(error, openai.APIStatusError) and error.status_code in MODERATION_DISABLED_STATUSES:
            return False
        # Every other SDK failure maps to a fixed code.
        raise AssistantError(_failure_code(error)) from None
    results = getattr(moderation, "results", None)
    flagged = getattr(results[0], "flagged", None) if isinstance(results, list) and results else None
    if not isinstance(flagged, bool):
        raise AssistantError("provider_bad_response")
    return flagged


def _answer_text(completion):
    """The completion's first choice content, stripped; empty or unparsable -> ``provider_bad_response``."""
    choices = getattr(completion, "choices", None)
    message = getattr(choices[0], "message", None) if isinstance(choices, list) and choices else None
    content = getattr(message, "content", None)
    if not isinstance(content, str) or not content.strip():
        raise AssistantError("provider_bad_response")
    return content.strip()


def _failure_code(error):
    if isinstance(error, openai.APITimeoutError):
        return "provider_timeout"
    if isinstance(error, openai.APIConnectionError):
        return "provider_unreachable"
    if isinstance(error, openai.APIStatusError):
        return {401: "provider_auth", 429: "provider_rate_limited"}.get(error.status_code, "provider_error")
    if isinstance(error, (openai.APIResponseValidationError, ValueError)):
        return "provider_bad_response"
    return "provider_error"

"""Thin, authorized, course-scoped JSON views.

The ``ask`` view owns HTTP concerns only (SPEC section 6 / plan section 5):

- parse the course key from the URL with ``CourseKey.from_string`` (never from
  the request body);
- authorize with ``access.authorize`` (anonymous/unenrolled/cross-course/non-
  staff -> 404);
- parse and validate the JSON ``{question}`` body (malformed JSON and blank /
  oversized / non-string questions -> 400 with a fixed safe message);
- resolve the validated course ``Configuration`` and build the real
  ``AssistantProvider``, then delegate to ``conversations.chat``;
- return ``{"answer": ...}`` on success or a stable learner-safe error on
  provider failure.

The provider SDK itself never appears here beyond constructing the package-
owned provider (SPEC section 6: provider SDK stays out of views and JS). CSRF
is enforced by Django's ``CsrfViewMiddleware``; there is deliberately no
``@csrf_exempt`` on these endpoints.
"""

from __future__ import annotations

import json

from django.http import Http404, JsonResponse
from django.views.decorators.http import require_GET, require_POST
from opaque_keys.edx.keys import CourseKey

from openedx_ai_assistant import access
from openedx_ai_assistant.configuration import (
    IncompleteConfiguration,
    MalformedConfiguration,
    resolve,
)
from openedx_ai_assistant.conversations import (
    INVALID_QUESTION_MESSAGE,
    InvalidQuestionError,
    chat,
    history as conversation_history,
    reset as conversation_reset,
    validate_question,
)
from openedx_ai_assistant.providers import (
    FLAGGED_INPUT_MESSAGE,
    PROVIDER_ERROR_MESSAGE,
    AssistantProvider,
    FlaggedInputError,
    ProviderError,
)

# Fixed, learner-safe error text. These never contain exception classes,
# provider bodies, endpoints, keys, or stack traces (SPEC section 10).
NOT_CONFIGURED_MESSAGE = "The AI assistant is not configured for this course."
CONFIGURATION_ERROR_MESSAGE = "The AI assistant is not available for this course."
INVALID_JSON_MESSAGE = "Invalid JSON body."

__all__ = ["ask", "history", "reset"]


def course_key_or_404(course_key_string):
    """Parse the URL course key; malformed keys are indistinguishable from 404."""
    try:
        return CourseKey.from_string(course_key_string)
    except Exception:  # noqa: BLE001 - invalid URL key is simply not found
        raise Http404() from None


def _resolve_configuration_or_error(course_key):
    """Resolve the course configuration or return a learner-safe JSON error.

    Returns ``(configuration, None)`` on success, or ``(None, error_response)``
    when the configuration is incomplete (404) or malformed (400). All three
    endpoints must produce the same learner-safe outcomes (SPEC section 3).
    """
    try:
        return resolve(course_key), None
    except IncompleteConfiguration:
        return None, JsonResponse(
            {"error": NOT_CONFIGURED_MESSAGE}, status=404
        )
    except MalformedConfiguration:
        return None, JsonResponse(
            {"error": CONFIGURATION_ERROR_MESSAGE}, status=400
        )


@require_GET
def history(request, course_key_string):
    """Return the stored server-side conversation for the URL course key.

    The course key comes only from the URL; the request body (if any) is
    deliberately ignored, so browser-supplied history can never reach this
    endpoint. Authorization is still mandatory for the read-only GET, and
    unauthorized users receive a plain 404 (SPEC section 2 / plan section 5).
    """
    course_key = course_key_or_404(course_key_string)
    access.authorize(request.user, course_key)

    _, error_response = _resolve_configuration_or_error(course_key)
    if error_response is not None:
        return error_response

    return JsonResponse(
        {"messages": conversation_history(request.user, course_key)}
    )


@require_POST
def reset(request, course_key_string):
    """Clear the stored server-side conversation for the URL course key.

    Authorization is mandatory and unauthorized users receive a plain 404
    (SPEC section 2 / plan section 5). On success, every stored message for
    ``(request.user, course_key)`` is cleared and the head row is reset so a
    fresh conversation starts at ``seq`` 1. Only the target user and course are
    touched; a later ``history`` request reflects the empty server truth.
    """
    course_key = course_key_or_404(course_key_string)
    access.authorize(request.user, course_key)

    _, error_response = _resolve_configuration_or_error(course_key)
    if error_response is not None:
        return error_response

    conversation_reset(request.user, course_key)
    return JsonResponse({"reset": True})


@require_POST
def ask(request, course_key_string):
    """Handle one ``ask`` request for the URL course key."""
    course_key = course_key_or_404(course_key_string)
    access.authorize(request.user, course_key)

    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": INVALID_JSON_MESSAGE}, status=400)

    if not isinstance(body, dict):
        return JsonResponse({"error": INVALID_JSON_MESSAGE}, status=400)

    try:
        question = validate_question(body.get("question"))
    except InvalidQuestionError:
        return JsonResponse({"error": INVALID_QUESTION_MESSAGE}, status=400)

    configuration, error_response = _resolve_configuration_or_error(course_key)
    if error_response is not None:
        return error_response

    provider = AssistantProvider(configuration)

    try:
        answer = chat(
            request.user,
            course_key,
            question,
            provider=provider,
            configuration=configuration,
        )
    except FlaggedInputError:
        return JsonResponse({"error": FLAGGED_INPUT_MESSAGE}, status=400)
    except ProviderError:
        return JsonResponse({"error": PROVIDER_ERROR_MESSAGE}, status=502)

    return JsonResponse({"answer": answer})

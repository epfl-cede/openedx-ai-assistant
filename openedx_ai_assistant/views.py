"""Thin JSON endpoints: authorize the request, call ``conversations``, map errors.

Every refusal is an ``AssistantError`` rendered as
``{"error": {"code": ..., "message": ...}}`` with the status from ``errors.ERRORS``.
"""

import json

from django.db import transaction
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from openedx_ai_assistant import conversations
from openedx_ai_assistant.access import authorize
from openedx_ai_assistant.errors import AssistantError
from openedx_ai_assistant.models import Message
from openedx_ai_assistant.rendering import render_markdown


def _error_response(error):
    return JsonResponse(
        {"error": {"code": error.code, "message": error.message}}, status=error.status
    )


def _message_json(message):
    """``{"role", "content"}``; assistant messages add their sanitized ``html`` (user text stays text)."""
    data = {"role": message.role, "content": message.content}
    if message.role == Message.ASSISTANT:
        data["html"] = render_markdown(message.content)
    return data


@require_GET
def history(request, course_id):
    """GET: the requesting user's conversation in the course."""
    try:
        access = authorize(request.user, course_id)
    except AssistantError as error:
        return _error_response(error)
    messages = conversations.history(request.user, access.course_key)
    return JsonResponse({"messages": [_message_json(message) for message in messages]})


# The LMS wraps requests in a transaction (ATOMIC_REQUESTS); ``conversations.ask``
# must call the gateway outside one and manages its own short transaction.
@transaction.non_atomic_requests
@require_POST
def ask(request, course_id):
    """POST ``{"question": str}``: answer it and return the stored question/answer pair."""
    try:
        access = authorize(request.user, course_id)
        question_message, answer_message = conversations.ask(
            request.user, access.course_key, access.config, _question_from(request)
        )
    except AssistantError as error:
        return _error_response(error)
    return JsonResponse(
        {"question": _message_json(question_message), "answer": _message_json(answer_message)}
    )


@require_POST
def reset(request, course_id):
    """POST: start a new, empty conversation for the requesting user in the course."""
    try:
        access = authorize(request.user, course_id)
    except AssistantError as error:
        return _error_response(error)
    conversations.reset(request.user, access.course_key)
    return JsonResponse({"messages": []})


def _question_from(request):
    """The ``question`` string of a JSON object body, else ``invalid_request``."""
    try:
        body = json.loads(request.body)
    except (UnicodeDecodeError, ValueError) as error:
        raise AssistantError("invalid_request") from error
    question = body.get("question") if isinstance(body, dict) else None
    if not isinstance(question, str):
        raise AssistantError("invalid_request")
    return question

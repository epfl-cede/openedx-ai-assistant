"""Thin JSON endpoints: authorize the request, call ``conversations``, map errors.

Every refusal is an ``AssistantError`` rendered as
``{"error": {"code": ..., "message": ...}}`` with the status from ``errors.ERRORS``.
"""

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from openedx_ai_assistant import conversations
from openedx_ai_assistant.access import authorize
from openedx_ai_assistant.errors import AssistantError


def _error_response(error):
    return JsonResponse(
        {"error": {"code": error.code, "message": error.message}}, status=error.status
    )


def _message_json(message):
    return {"role": message.role, "content": message.content}


@require_GET
def history(request, course_id):
    """GET: the requesting user's conversation in the course."""
    try:
        access = authorize(request.user, course_id)
    except AssistantError as error:
        return _error_response(error)
    messages = conversations.history(request.user, access.course_key)
    return JsonResponse({"messages": [_message_json(message) for message in messages]})

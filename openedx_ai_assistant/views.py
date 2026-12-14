"""Thin authorized JSON adapters for course-scoped conversations."""

import json
from functools import wraps

from django.core.exceptions import PermissionDenied
from django.http import Http404, JsonResponse
from django.views.decorators.http import require_http_methods

from openedx_ai_assistant import configuration, conversations, lms
from openedx_ai_assistant.providers import ProviderError

PUBLIC_ERRORS = {
    "access_denied": (403, "You do not have access to this AI Assistant."),
    "course_not_found": (404, "The requested course was not found."),
    "not_configured": (409, "AI Assistant is not configured for this course."),
    "invalid_json": (400, "Send a JSON object with a question."),
    "invalid_question": (
        400,
        "Question must contain 1 to 4000 non-whitespace characters.",
    ),
    "reset_conflict": (409, "This conversation was reset. Please try again."),
}


def _error(code, status=None, message=None):
    default_status, default_message = PUBLIC_ERRORS.get(code, (502, message))
    return JsonResponse(
        {"error": code, "message": message or default_message},
        status=status or default_status,
    )


def _authorized(view):
    @wraps(view)
    def wrapped(request, course_id):
        if not request.user.is_authenticated:
            return _error("access_denied")
        try:
            course = lms.get_authorized_course(request.user, course_id)
            resolved = configuration.resolve_course_config(course.id)
        except (Http404, ValueError):
            return _error("course_not_found")
        except PermissionDenied:
            return _error("access_denied")
        if resolved.status is not configuration.ConfigStatus.CONFIGURED:
            return _error("not_configured")
        if not configuration.user_can_access(resolved.config, request.user, course):
            return _error("access_denied")
        return view(request, course.id)

    return wrapped


@require_http_methods(["GET"])
@_authorized
def history(request, course_key):
    """Return only the authenticated user's history in the authorized course."""
    return JsonResponse(
        {
            "messages": conversations.get_history(request.user, course_key),
        }
    )


@require_http_methods(["POST"])
@_authorized
def ask(request, course_key):
    """Accept one server-validated question; never accept browser history."""
    if request.content_type != "application/json":
        return _error("invalid_json")
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _error("invalid_json")
    if not isinstance(payload, dict) or "question" not in payload:
        return _error("invalid_json")
    try:
        result = conversations.ask(request.user, course_key, payload["question"])
    except ValueError:
        return _error("invalid_question")
    except ProviderError as error:
        status = {"timeout": 504, "flagged": 400}.get(error.code, 502)
        return _error(error.code, status=status, message=str(error))
    if result is None:
        return _error("reset_conflict")
    return JsonResponse({"question": result.question, "answer": result.answer})


@require_http_methods(["POST"])
@_authorized
def reset(request, course_key):
    """Reset only the authenticated user's authorized-course conversation."""
    conversations.reset(request.user, course_key)
    return JsonResponse({"messages": []})

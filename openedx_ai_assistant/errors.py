"""Learner-safe errors: the single code -> (HTTP status, message) table.

Messages are fixed strings; no exception text, setting value, URL or key ever
reaches a learner through an ``AssistantError``.
"""

ERRORS = {
    "authentication_required": (401, "Please sign in to use the AI Assistant."),
    "forbidden": (403, "You do not have access to the AI Assistant for this course."),
    "not_found": (404, "Course not found."),
    "not_configured": (503, "The AI Assistant is not configured for this course yet."),
    "misconfigured": (
        503,
        "The AI Assistant is unavailable because of a course configuration problem. "
        "Please contact the course team.",
    ),
    "invalid_request": (400, "The request could not be understood."),
    "question_blank": (400, "Please enter a question."),
    "question_too_long": (
        400,
        "Your question is too long. Please keep it under 4000 characters.",
    ),
    "content_flagged": (
        422,
        "Your question may contain disallowed content. Please revise your question.",
    ),
    "provider_auth": (
        502,
        "The AI service rejected the course's credentials. Please contact the course team.",
    ),
    "provider_timeout": (
        504,
        "The AI service did not respond within 30 seconds. Please try again.",
    ),
    "provider_unreachable": (503, "Could not reach the AI service. Please try again later."),
    "provider_rate_limited": (
        429,
        "The AI service is receiving too many requests right now. "
        "Please wait a moment and try again.",
    ),
    "provider_bad_response": (
        502,
        "The AI service returned an empty or invalid response. Please try again.",
    ),
    "provider_error": (
        502,
        "Something went wrong while contacting the AI service. Please try again.",
    ),
    "conversation_reset": (
        409,
        "The conversation was reset while this answer was being prepared. Please ask again.",
    ),
}


class AssistantError(Exception):
    """A request the assistant refuses, identified by a code from ``ERRORS``."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code
        self.status, self.message = ERRORS[code]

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
}


class AssistantError(Exception):
    """A request the assistant refuses, identified by a code from ``ERRORS``."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code
        self.status, self.message = ERRORS[code]

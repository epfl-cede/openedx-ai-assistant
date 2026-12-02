"""The one authorization rule for the AI Assistant (tab, fragment and endpoints).

A user may use the assistant of a course when the platform's ``EnrolledTab``
rule admits them (authenticated, and enrolled or course staff) and the course's
``ai_assistant`` settings are valid. Membership is checked first, so
non-members never learn the configuration state.
"""

from dataclasses import dataclass

from opaque_keys import InvalidKeyError
from opaque_keys.edx.keys import CourseKey

from openedx_ai_assistant import lms
from openedx_ai_assistant.configuration import (
    INCOMPLETE,
    AssistantConfig,
    ConfigurationError,
    parse_assistant_settings,
)
from openedx_ai_assistant.errors import AssistantError


@dataclass(frozen=True)
class CourseAccess:
    """An authorized user's view of one course: its key, block and assistant settings."""

    course_key: CourseKey
    course: object
    config: AssistantConfig


def assistant_config_for(user, course):
    """The course's ``AssistantConfig`` for ``user``, or raise ``AssistantError``.

    ``course`` is the course block or a ``CourseOverview`` (the Learning MFE's
    ``course_metadata`` view builds the tab list from one).

    Codes: ``authentication_required``, ``forbidden``, ``not_configured``
    (incomplete settings), ``misconfigured`` (malformed settings).
    """
    _require_authenticated(user)
    if not lms.EnrolledTab.is_enabled(course, user=user):
        raise AssistantError("forbidden")
    try:
        return parse_assistant_settings(_other_course_settings(course))
    except ConfigurationError as error:
        code = "not_configured" if error.kind == INCOMPLETE else "misconfigured"
        raise AssistantError(code) from error


def authorize(user, course_id):
    """``CourseAccess`` for ``user`` to the course ``course_id`` (a string), or raise ``AssistantError``.

    Order: course key (``not_found``) -> authenticated -> course exists
    (``not_found``) -> membership -> configuration, as ``assistant_config_for``.
    """
    try:
        course_key = CourseKey.from_string(course_id)
    except InvalidKeyError as error:
        raise AssistantError("not_found") from error
    # Before the course lookup: anonymous requests never reach the modulestore.
    _require_authenticated(user)
    course = lms.get_course(course_key)
    if course is None:
        raise AssistantError("not_found")
    return CourseAccess(course_key, course, assistant_config_for(user, course))


def _other_course_settings(course):
    """The block field ``other_course_settings``; ``None`` if the course block is missing.

    A ``CourseOverview`` lacks the field, so its course block is loaded by ``id``.
    """
    if hasattr(course, "other_course_settings"):
        return course.other_course_settings
    block = lms.get_course(course.id)
    return None if block is None else block.other_course_settings


def _require_authenticated(user):
    if user is None or not user.is_authenticated:
        raise AssistantError("authentication_required")

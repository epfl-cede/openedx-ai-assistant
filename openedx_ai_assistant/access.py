"""Single package-owned authorization rule (SPEC section 2 / plan section 5).

``is_enrolled_or_staff`` is the one spelling of "authenticated AND (enrolled
OR staff)" used by the fragment page and every chat/history/reset endpoint.
``authorize`` is the raising form the HTTP views call first: any unauthorized
or anonymous user receives a plain 404 with no information about whether the
course, the configuration, or the assistant exists. Menu visibility is never
trusted as authorization.

All LMS access helpers are reached through the ``lms.py`` adapters so tests can
replace them with source-verified fakes (SPEC section 8).
"""

from __future__ import annotations

from django.http import Http404

import openedx_ai_assistant.lms as lms

__all__ = ["authorize", "is_enrolled_or_staff"]


def is_enrolled_or_staff(user, course_key):
    """Return ``True`` when ``user`` may access ``course_key``.

    The user must be authenticated and either enrolled in the course or have
    ``staff`` access to it. ``has_access`` receives the resolved course block
    (fetched through ``lms.get_course``) plus the course key, matching the
    edx-platform call shape in IMPLEMENTATION_PLAN.md section 2.4.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return False

    if lms.CourseEnrollment.is_enrolled(user, course_key):
        return True

    try:
        course = lms.get_course(course_key)
    except Exception:  # noqa: BLE001 - a failed course fetch denies access
        return False
    if course is None:
        return False

    return bool(lms.has_access(user, "staff", course, course_key))


def authorize(user, course_key):
    """Authorize ``user`` for ``course_key`` or raise ``Http404``.

    Unauthorized and anonymous users get a 404, never an error that reveals
    the course or assistant's existence (SPEC section 10).
    """
    if not is_enrolled_or_staff(user, course_key):
        raise Http404()

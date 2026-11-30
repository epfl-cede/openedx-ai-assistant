"""Thin adapters over edx-platform APIs.

This is the **only** module in ``openedx_ai_assistant`` that imports
edx-platform modules. Every edx-platform symbol used anywhere else in the
package must be reached through one of these adapters, so tests can replace the
adapters with source-verified fakes (SPEC section 8 / plan section 2.4).

``CourseKeyField`` is re-exported directly from ``opaque_keys`` (a declared pip
dependency), not from the deprecated edx-platform wrapper (plan section 2.4
decision).
"""

from common.djangoapps.student.models import CourseEnrollment
from lms.djangoapps.courseware.access import has_access
from lms.djangoapps.courseware.courses import (
    get_course,
    get_course_overview_with_access,
    get_course_with_access,
)
from lms.djangoapps.courseware.tabs import EnrolledTab
from opaque_keys.edx.django.models import CourseKeyField
from openedx.core.djangoapps.plugin_api.views import EdxFragmentView
from xmodule.tabs import TabFragmentViewMixin

__all__ = [
    "EnrolledTab",
    "TabFragmentViewMixin",
    "EdxFragmentView",
    "CourseEnrollment",
    "has_access",
    "get_course",
    "get_course_with_access",
    "get_course_overview_with_access",
    "CourseKeyField",
]

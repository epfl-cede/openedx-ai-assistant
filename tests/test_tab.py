"""The ``ai_assistant`` course tab, through the attributes and methods edx-platform uses.

The LMS loads the tab class from the ``openedx.course_tab`` entry point
(``openedx/core/lib/course_tabs.py``), instantiates dynamic tabs as
``tab_type({})`` and keeps them only if ``tab_type.is_enabled(course, user=user)``
(``lms/djangoapps/courseware/tabs.py`` ``_get_dynamic_tabs``); the menu link
comes from ``tab.link_func(course, reverse_func)``. edx-platform is the
source-verified fake installed by ``tests/conftest.py``.
"""

from importlib import metadata

import pytest
from django.contrib.auth.models import AnonymousUser
from opaque_keys.edx.keys import CourseKey

from tests import fake_lms

COURSE_KEY = CourseKey.from_string("course-v1:edX+Demo+2025")
OTHER_COURSE_KEY = CourseKey.from_string("course-v1:edX+Other+2025")

COMPLETE_SETTINGS = {
    "ai_assistant": {
        "base_url": "https://gateway.example.com/v1",
        "model_name": "provider-model-id",
    }
}


@pytest.fixture
def tab_class():
    """The class the LMS gets from the ``openedx.course_tab`` entry point."""
    (entry_point,) = [
        ep
        for ep in metadata.entry_points(group="openedx.course_tab")
        if ep.name == "ai_assistant"
    ]
    return entry_point.load()


def add_course(course_key=COURSE_KEY, other_course_settings=COMPLETE_SETTINGS):
    return fake_lms.add_course(
        fake_lms.FakeCourse(id=course_key, other_course_settings=other_course_settings)
    )


@pytest.fixture
def make_user(django_user_model):
    def make(username="learner", **fields):
        return django_user_model.objects.create_user(username=username, **fields)

    return make


# --- attributes ---------------------------------------------------------------


def test_tab_type_title_and_priority(tab_class):
    assert tab_class.type == "ai_assistant"
    assert tab_class.title == "AI Assistant"
    assert tab_class.priority == 45


def test_tab_is_dynamic_and_never_added_to_new_courses(tab_class):
    assert tab_class.is_dynamic is True
    assert tab_class.is_default is False


def test_dynamic_tab_instance_is_named_ai_assistant(tab_class):
    tab = tab_class({})

    assert tab.type == "ai_assistant"
    assert tab.name == "AI Assistant"
    assert tab.tab_id == "ai_assistant"
    assert tab.course_staff_only is False


def test_tab_links_to_the_generic_course_tab_view(tab_class):
    course = add_course()

    def reverse_course_tab_view(name, args):
        assert name == "course_tab_view"
        course_id, tab_type = args
        return f"/courses/{course_id}/tab/{tab_type}/"

    tab = tab_class({})

    assert tab.link_func(course, reverse_course_tab_view) == (
        "/courses/course-v1:edX+Demo+2025/tab/ai_assistant/"
    )
    assert tab.url_slug == "tab/ai_assistant"


# --- enablement -----------------------------------------------------------------


@pytest.mark.django_db
def test_enabled_for_enrolled_learner_with_complete_configuration(tab_class, make_user):
    course = add_course()
    learner = make_user()
    fake_lms.enroll(learner, COURSE_KEY)

    assert tab_class.is_enabled(course, user=learner) is True


@pytest.mark.django_db
def test_enabled_for_course_staff_who_is_not_enrolled(tab_class, make_user):
    course = add_course()
    instructor = make_user("instructor")
    fake_lms.make_staff(instructor, COURSE_KEY)

    assert tab_class.is_enabled(course, user=instructor) is True


@pytest.mark.django_db
def test_enabled_for_global_staff_who_is_not_enrolled(tab_class, make_user):
    course = add_course()
    staff = make_user("staff", is_staff=True)

    assert tab_class.is_enabled(course, user=staff) is True


def test_disabled_for_anonymous_user(tab_class):
    course = add_course()

    assert tab_class.is_enabled(course, user=AnonymousUser()) is False


def test_disabled_without_user(tab_class):
    course = add_course()

    assert tab_class.is_enabled(course) is False


@pytest.mark.django_db
def test_disabled_for_unenrolled_user(tab_class, make_user):
    course = add_course()
    outsider = make_user("outsider")

    assert tab_class.is_enabled(course, user=outsider) is False


@pytest.mark.django_db
def test_disabled_for_learner_enrolled_only_in_another_course(tab_class, make_user):
    course = add_course()
    add_course(OTHER_COURSE_KEY)
    learner = make_user()
    fake_lms.enroll(learner, OTHER_COURSE_KEY)
    fake_lms.make_staff(learner, OTHER_COURSE_KEY)

    assert tab_class.is_enabled(course, user=learner) is False


@pytest.mark.django_db
def test_another_courses_configuration_does_not_enable_the_tab(tab_class, make_user):
    unconfigured = add_course(other_course_settings={})
    add_course(OTHER_COURSE_KEY)
    learner = make_user()
    fake_lms.enroll(learner, COURSE_KEY)
    fake_lms.enroll(learner, OTHER_COURSE_KEY)

    assert tab_class.is_enabled(unconfigured, user=learner) is False


# The Learning MFE's course_metadata view builds the tab list from a CourseOverview
# (lms/djangoapps/course_home_api/course_metadata/views.py), not the course block.


@pytest.mark.django_db
def test_enabled_when_the_lms_passes_a_course_overview(tab_class, make_user):
    add_course()
    learner = make_user()
    fake_lms.enroll(learner, COURSE_KEY)

    overview = fake_lms.FakeCourseOverview(id=COURSE_KEY)

    assert tab_class.is_enabled(overview, user=learner) is True


@pytest.mark.django_db
def test_disabled_when_the_lms_passes_an_unconfigured_course_overview(tab_class, make_user):
    add_course(other_course_settings={})
    learner = make_user()
    fake_lms.enroll(learner, COURSE_KEY)

    overview = fake_lms.FakeCourseOverview(id=COURSE_KEY)

    assert tab_class.is_enabled(overview, user=learner) is False


@pytest.mark.django_db
def test_disabled_when_the_course_overview_has_no_course_block(tab_class, make_user):
    learner = make_user()
    fake_lms.enroll(learner, COURSE_KEY)

    overview = fake_lms.FakeCourseOverview(id=COURSE_KEY)

    assert tab_class.is_enabled(overview, user=learner) is False


INCOMPLETE_SETTINGS = {
    "no other course settings": {},
    "section not an object": {"ai_assistant": "https://gateway.example.com/v1"},
    "missing base_url": {"ai_assistant": {"model_name": "provider-model-id"}},
    "blank model_name": {
        "ai_assistant": {"base_url": "https://gateway.example.com/v1", "model_name": "  "}
    },
}

MALFORMED_SETTINGS = {
    "base_url without http(s) scheme": {
        "ai_assistant": {"base_url": "ftp://gateway.example.com", "model_name": "m"}
    },
    "max_tokens out of range": {
        "ai_assistant": {
            "base_url": "https://gateway.example.com/v1",
            "model_name": "m",
            "max_tokens": 0,
        }
    },
    "include_course_overview not a boolean": {
        "ai_assistant": {
            "base_url": "https://gateway.example.com/v1",
            "model_name": "m",
            "include_course_overview": "yes",
        }
    },
}


@pytest.mark.django_db
@pytest.mark.parametrize("user_role", ["learner", "staff"])
@pytest.mark.parametrize(
    "other_course_settings",
    [*INCOMPLETE_SETTINGS.values(), *MALFORMED_SETTINGS.values()],
    ids=[*INCOMPLETE_SETTINGS, *MALFORMED_SETTINGS],
)
def test_disabled_for_members_when_configuration_is_incomplete_or_malformed(
    tab_class, make_user, other_course_settings, user_role
):
    course = add_course(other_course_settings=other_course_settings)
    member = make_user(user_role)
    if user_role == "staff":
        fake_lms.make_staff(member, COURSE_KEY)
    else:
        fake_lms.enroll(member, COURSE_KEY)

    assert tab_class.is_enabled(course, user=member) is False

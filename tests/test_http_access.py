"""Course-scoped history endpoint: who may read a conversation, over HTTP.

Requests go through the Django test client against ``tests/urls.py``, which
mounts the plugin URLs exactly as the LMS does (``get_plugin_url_patterns``).
edx-platform is the source-verified fake installed by ``tests/conftest.py``.
"""

import pytest
from opaque_keys.edx.keys import CourseKey

from tests import fake_lms

COURSE_ID = "course-v1:edX+Demo+2025"
OTHER_COURSE_ID = "course-v1:edX+Other+2025"
COURSE_KEY = CourseKey.from_string(COURSE_ID)
OTHER_COURSE_KEY = CourseKey.from_string(OTHER_COURSE_ID)

COMPLETE_SETTINGS = {
    "ai_assistant": {
        "base_url": "https://gateway.example.com/v1",
        "model_name": "provider-model-id",
        "api_key": "sk-course-secret-value",
    }
}

pytestmark = pytest.mark.django_db


def history_url(course_id=COURSE_ID):
    return f"/ai_assistant/courses/{course_id}/history/"


def add_course(course_key=COURSE_KEY, other_course_settings=COMPLETE_SETTINGS, **fields):
    return fake_lms.add_course(
        fake_lms.FakeCourse(id=course_key, other_course_settings=other_course_settings, **fields)
    )


@pytest.fixture
def make_user(django_user_model):
    def make(username="learner", **fields):
        return django_user_model.objects.create_user(username=username, **fields)

    return make


@pytest.fixture
def learner(make_user):
    return make_user("learner")


def get_history(client, user=None, course_id=COURSE_ID):
    if user is not None:
        client.force_login(user)
    return client.get(history_url(course_id))


def assert_error(response, status, code):
    assert response.status_code == status
    assert response["Content-Type"] == "application/json"
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]


# --- members ----------------------------------------------------------------------


def test_enrolled_learner_gets_an_empty_history(client, learner):
    add_course()
    fake_lms.enroll(learner, COURSE_KEY)

    response = get_history(client, learner)

    assert response.status_code == 200
    assert response["Content-Type"] == "application/json"
    assert response.json() == {"messages": []}


def test_course_staff_who_is_not_enrolled_gets_history(client, make_user):
    add_course()
    instructor = make_user("instructor")
    fake_lms.make_staff(instructor, COURSE_KEY)

    response = get_history(client, instructor)

    assert response.status_code == 200
    assert response.json() == {"messages": []}


def test_global_staff_who_is_not_enrolled_gets_history(client, make_user):
    add_course()
    staff = make_user("staff", is_staff=True)

    response = get_history(client, staff)

    assert response.status_code == 200
    assert response.json() == {"messages": []}


# --- non-members ------------------------------------------------------------------


def test_anonymous_request_requires_authentication(client):
    add_course()

    assert_error(get_history(client), 401, "authentication_required")


def test_unenrolled_user_is_forbidden(client, learner):
    add_course()

    assert_error(get_history(client, learner), 403, "forbidden")


def test_unenrolled_user_is_forbidden_on_a_public_course(client, learner):
    add_course(course_visibility="public")

    assert_error(get_history(client, learner), 403, "forbidden")


def test_anonymous_request_is_rejected_on_a_public_course(client):
    add_course(course_visibility="public")

    assert_error(get_history(client), 401, "authentication_required")


def test_learner_enrolled_in_another_course_is_forbidden(client, learner):
    add_course()
    add_course(OTHER_COURSE_KEY)
    fake_lms.enroll(learner, OTHER_COURSE_KEY)

    assert_error(get_history(client, learner), 403, "forbidden")


def test_non_member_does_not_learn_the_configuration_state(client, learner):
    add_course(other_course_settings={})

    assert_error(get_history(client, learner), 403, "forbidden")


# --- course lookup ----------------------------------------------------------------


@pytest.mark.parametrize("course_id", ["not-a-course-key", "course-v1:edX+Demo"])
def test_unparsable_course_id_is_not_found(client, learner, course_id):
    add_course()
    fake_lms.enroll(learner, COURSE_KEY)

    assert_error(get_history(client, learner, course_id), 404, "not_found")


def test_unknown_course_is_not_found(client, learner):
    add_course()
    fake_lms.enroll(learner, COURSE_KEY)

    assert_error(get_history(client, learner, "course-v1:edX+Missing+2025"), 404, "not_found")


# --- configuration ----------------------------------------------------------------


def test_incomplete_configuration_is_not_configured(client, learner):
    add_course(other_course_settings={"ai_assistant": {"base_url": "https://gateway.example.com/v1"}})
    fake_lms.enroll(learner, COURSE_KEY)

    assert_error(get_history(client, learner), 503, "not_configured")


def test_missing_configuration_is_not_configured(client, learner):
    add_course(other_course_settings={})
    fake_lms.enroll(learner, COURSE_KEY)

    assert_error(get_history(client, learner), 503, "not_configured")


def test_malformed_configuration_is_misconfigured(client, learner):
    add_course(
        other_course_settings={
            "ai_assistant": {
                "base_url": "ftp://gateway.example.com/v1",
                "model_name": "provider-model-id",
            }
        }
    )
    fake_lms.enroll(learner, COURSE_KEY)

    assert_error(get_history(client, learner), 503, "misconfigured")


def test_another_courses_configuration_is_not_used(client, learner):
    add_course(other_course_settings={})
    add_course(OTHER_COURSE_KEY)
    fake_lms.enroll(learner, COURSE_KEY)
    fake_lms.enroll(learner, OTHER_COURSE_KEY)

    assert_error(get_history(client, learner), 503, "not_configured")


# --- method and secrecy -----------------------------------------------------------


def test_post_to_history_is_method_not_allowed(client, learner):
    add_course()
    fake_lms.enroll(learner, COURSE_KEY)
    client.force_login(learner)

    response = client.post(history_url())

    assert response.status_code == 405


def test_responses_never_contain_course_settings(client, learner, make_user):
    add_course()
    fake_lms.enroll(learner, COURSE_KEY)
    outsider = make_user("outsider")

    bodies = [
        get_history(client, learner).content.decode(),
        get_history(client, outsider).content.decode(),
    ]

    for body in bodies:
        assert "sk-course-secret-value" not in body
        assert "gateway.example.com" not in body
        assert "provider-model-id" not in body

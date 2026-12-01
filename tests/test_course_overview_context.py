"""Public course information in the system prompt (SPEC sections 2 and 4), over HTTP.

The course is the source-verified fake modulestore course (``tests/fake_lms.py``);
the system message is observed in the chat request the fake AI gateway records
(``tests/fake_gateway.py``).
"""

import json
from datetime import datetime, timedelta, timezone

import pytest
from opaque_keys.edx.keys import CourseKey

from tests import fake_lms
from tests.fake_lms import FakeBlock, FakeCourse

COURSE_ID = "course-v1:EPFL+Bio101+2025_T1"
COURSE_KEY = CourseKey.from_string(COURSE_ID)
CONTEXT_TEXT = "You tutor the Biology course."
OVERVIEW_INTRO = "\n\nGeneral information about this course:\n"
API_KEY = "sk-course-secret-value"
BASE_URL = "https://gateway.example.com/v1"

pytestmark = pytest.mark.django_db


def course_settings(**overrides):
    section = {
        "base_url": BASE_URL,
        "model_name": "provider-model-id",
        "api_key": API_KEY,
        "context_text": CONTEXT_TEXT,
    }
    section.update(overrides)
    return {"ai_assistant": section}


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


def add_course(course_id=COURSE_ID, settings=None, **fields):
    return fake_lms.add_course(
        FakeCourse(
            id=CourseKey.from_string(course_id),
            other_course_settings=settings or course_settings(),
            **fields,
        )
    )


@pytest.fixture
def learner(django_user_model):
    return django_user_model.objects.create_user(username="learner")


@pytest.fixture
def learner_client(client, learner):
    client.force_login(learner)
    return client


def system_message(client, gateway, learner, course_id=COURSE_ID):
    """The system message the gateway receives for a question in ``course_id``."""
    fake_lms.enroll(learner, CourseKey.from_string(course_id))
    response = client.post(
        f"/ai_assistant/courses/{course_id}/ask/",
        data=json.dumps({"question": "What is this course about?"}),
        content_type="application/json",
    )
    assert response.status_code == 200, response.content
    system = gateway.completion_requests()[-1].json["messages"][0]
    assert system["role"] == "system"
    return system["content"]


def overview_in(system):
    assert system.startswith(CONTEXT_TEXT + OVERVIEW_INTRO), system
    return system[len(CONTEXT_TEXT + OVERVIEW_INTRO):]


def biology_course():
    return add_course(
        display_name="Introduction to <b>Biology</b>",
        self_paced=True,
        start=utc(2025, 9, 15, 8, 0),
        end=utc(2026, 1, 31),
        enrollment_start=utc(2025, 8, 1),
        children=[
            FakeBlock("Week 1: Cells", [FakeBlock("The cell membrane"), FakeBlock("Organelles")]),
            FakeBlock("Week 2: Genes", [FakeBlock("DNA", [FakeBlock("Unit: DNA quiz answer key")])]),
            FakeBlock("Exam solutions", [FakeBlock("Solution 1")], visible_to_staff_only=True),
            FakeBlock("Hidden chapter", [FakeBlock("Hidden lesson")], hide_from_toc=True),
            FakeBlock(
                "Week 3: Evolution",
                [
                    FakeBlock("Selection"),
                    FakeBlock("Staff notes", visible_to_staff_only=True),
                    FakeBlock("Unlisted lesson", hide_from_toc=True),
                    FakeBlock("Drift"),
                ],
            ),
            FakeBlock("Wrap-up"),
        ],
    )


# --- content ----------------------------------------------------------------------


def test_system_message_carries_heading_dates_about_items_and_public_structure(
    learner_client, learner, gateway
):
    biology_course()
    fake_lms.set_about_html(
        COURSE_KEY,
        "short_description",
        "<p>Cells, <em>genes</em> and evolution.</p><script>alert('x')</script>",
    )
    fake_lms.set_about_html(
        COURSE_KEY, "instructor", "<ul><li>Dr. Ada Smith</li>, <li>Prof. Bo Lee</li></ul>"
    )

    system = system_message(learner_client, gateway, learner)

    assert overview_in(system) == (
        "Course: Introduction to Biology (EPFL Bio101, run 2025_T1) (self-paced)\n"
        "Dates: Start: 15 Sep 2025; End: 31 Jan 2026; Enrollment start: 01 Aug 2025\n"
        "Description: Cells, genes and evolution.\n"
        "Instructors: Dr. Ada Smith, Prof. Bo Lee\n"
        "Course structure:\n"
        "- Week 1: Cells: The cell membrane; Organelles\n"
        "- Week 2: Genes: DNA\n"
        "- Week 3: Evolution: Selection; Drift\n"
        "- Wrap-up"
    )


def test_staff_only_and_hidden_blocks_and_unit_content_stay_out_of_the_prompt(
    learner_client, learner, gateway
):
    biology_course()

    system = system_message(learner_client, gateway, learner)

    for private in (
        "Exam solutions", "Solution 1", "Hidden chapter", "Hidden lesson",
        "Staff notes", "Unlisted lesson", "DNA quiz answer key",
    ):
        assert private not in system


def test_unreleased_and_group_restricted_blocks_stay_out_of_the_prompt(
    learner_client, learner, gateway
):
    # Learners cannot see these titles in the outline yet (unreleased) or outside
    # their content group/cohort; the overview is cached per course, not per user.
    next_month = datetime.now(timezone.utc) + timedelta(days=30)
    add_course(
        children=[
            FakeBlock(
                "Week 1: Basics",
                [
                    FakeBlock("Released lesson"),
                    FakeBlock("Surprise quiz next week", start=next_month),
                    FakeBlock("Honors track lesson", group_access={50: [1]}),
                    FakeBlock("Lesson for every group", group_access={50: []}),
                ],
            ),
            FakeBlock("Final exam reveal", [FakeBlock("Exam topics")], start=next_month),
            FakeBlock("Cohort A chapter", [FakeBlock("Cohort A lesson")], group_access={51: [2]}),
        ],
    )

    overview = overview_in(system_message(learner_client, gateway, learner))

    assert overview.endswith(
        "Course structure:\n- Week 1: Basics: Released lesson; Lesson for every group"
    ), overview
    for private in (
        "Surprise quiz", "Honors track", "Final exam reveal", "Exam topics", "Cohort A",
    ):
        assert private not in overview


def test_default_start_sentinel_is_never_presented_as_a_date(learner_client, learner, gateway):
    add_course(
        start=fake_lms.DEFAULT_START_DATE,
        enrollment_start=fake_lms.DEFAULT_START_DATE,
        end=utc(2026, 6, 30),
    )

    overview = overview_in(system_message(learner_client, gateway, learner))

    assert overview == "Course: Demo Course (EPFL Bio101, run 2025_T1)\nDates: End: 30 Jun 2026"
    assert "2030" not in overview


def test_course_without_dates_about_items_or_structure_has_only_the_heading(
    learner_client, learner, gateway
):
    add_course(display_name="Physics", start=fake_lms.DEFAULT_START_DATE)

    overview = overview_in(system_message(learner_client, gateway, learner))

    assert overview == "Course: Physics (EPFL Bio101, run 2025_T1)"


def test_overview_is_omitted_when_include_course_overview_is_false(learner_client, learner, gateway):
    biology_course().other_course_settings = course_settings(include_course_overview=False)
    fake_lms.set_about_html(COURSE_KEY, "short_description", "Cells and genes.")

    assert system_message(learner_client, gateway, learner) == CONTEXT_TEXT


def test_prompt_never_contains_credentials_gateway_url_or_settings(learner_client, learner, gateway):
    biology_course()

    system = system_message(learner_client, gateway, learner)

    for secret in (API_KEY, BASE_URL, "gateway.example.com", "ai_assistant", "model_name", "provider-model-id"):
        assert secret not in system


def test_unavailable_course_structure_leaves_only_the_context_text(learner_client, learner, gateway):
    course = biology_course()

    def broken_children():
        raise RuntimeError("modulestore unavailable")

    course.get_children = broken_children

    assert system_message(learner_client, gateway, learner) == CONTEXT_TEXT


# --- caps: 2500 characters, 30 chapters, 12 subsections, 500 per about item ------------


def test_structure_lists_at_most_30_chapters(learner_client, learner, gateway):
    add_course(children=[FakeBlock(f"Chapter {number:02d}") for number in range(1, 32)])

    overview = overview_in(system_message(learner_client, gateway, learner))

    assert overview.endswith("\n- Chapter 29\n- Chapter 30")
    assert "Chapter 31" not in overview


def test_chapter_lists_at_most_12_subsections(learner_client, learner, gateway):
    lessons = [FakeBlock(f"Lesson {number:02d}") for number in range(1, 14)]
    add_course(children=[FakeBlock("Week 1", lessons)])

    overview = overview_in(system_message(learner_client, gateway, learner))

    assert overview.endswith(
        "- Week 1: Lesson 01; Lesson 02; Lesson 03; Lesson 04; Lesson 05; Lesson 06; "
        "Lesson 07; Lesson 08; Lesson 09; Lesson 10; Lesson 11; Lesson 12"
    )


def test_staff_only_subsections_do_not_count_towards_the_cap(learner_client, learner, gateway):
    lessons = [FakeBlock("Staff notes", visible_to_staff_only=True)] + [
        FakeBlock(f"Lesson {number:02d}") for number in range(1, 13)
    ]
    add_course(children=[FakeBlock("Week 1", lessons)])

    overview = overview_in(system_message(learner_client, gateway, learner))

    assert overview.endswith("Lesson 11; Lesson 12")


def test_about_items_are_capped_at_500_characters(learner_client, learner, gateway):
    add_course(display_name="Physics")
    fake_lms.set_about_html(COURSE_KEY, "short_description", "d" * 600)
    fake_lms.set_about_html(COURSE_KEY, "instructor", "<p>" + "i" * 501 + "</p>")

    overview = overview_in(system_message(learner_client, gateway, learner))

    assert overview == (
        "Course: Physics (EPFL Bio101, run 2025_T1)\n"
        f"Description: {'d' * 500}\n"
        f"Instructors: {'i' * 500}"
    )


def test_course_name_is_capped_at_200_and_block_names_at_120_characters(
    learner_client, learner, gateway
):
    add_course(display_name="N" * 250, children=[FakeBlock("C" * 150, [FakeBlock("S" * 130)])])

    overview = overview_in(system_message(learner_client, gateway, learner))

    assert overview == (
        f"Course: {'N' * 200} (EPFL Bio101, run 2025_T1)\n"
        "Course structure:\n"
        f"- {'C' * 120}: {'S' * 120}"
    )


def test_overview_is_capped_at_2500_characters(learner_client, learner, gateway):
    chapter_names = [f"Chapter {number:02d} " + "x" * 100 for number in range(1, 31)]
    add_course(display_name="Physics", children=[FakeBlock(name) for name in chapter_names])
    uncapped = "Course: Physics (EPFL Bio101, run 2025_T1)\nCourse structure:\n" + "\n".join(
        f"- {name}" for name in chapter_names
    )
    assert len(uncapped) > 2500

    overview = overview_in(system_message(learner_client, gateway, learner))

    assert len(overview) == 2500
    assert uncapped.startswith(overview)


# --- cache: per course ------------------------------------------------------------


def test_overview_is_cached_per_course(learner_client, learner, gateway):
    biology = biology_course()
    add_course("course-v1:EPFL+Phys101+2025_T1", display_name="Physics")

    first = system_message(learner_client, gateway, learner)
    biology.display_name = "Renamed in Studio"
    again = system_message(learner_client, gateway, learner)
    physics = system_message(learner_client, gateway, learner, "course-v1:EPFL+Phys101+2025_T1")

    assert again == first
    assert overview_in(physics) == "Course: Physics (EPFL Phys101, run 2025_T1)"

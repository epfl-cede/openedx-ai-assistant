"""Public course facts for the assistant's system prompt.

Ports the reference XBlock's course-overview behaviour with this package's own
code: heading, dates, about-page description and instructors, and the course
structure (chapter and subsection titles) read from the modulestore course
block. Only what every enrolled learner can see in the course outline is used
(the overview is cached per course, not per user): chapters and subsections
that are staff-only, hidden from the table of contents, not yet released, or
restricted to content groups/cohorts are skipped together with their children,
unit content is never read, and course settings never take part.
"""

import logging
import re
from datetime import datetime, timezone
from html.parser import HTMLParser

from django.core.cache import cache

from openedx_ai_assistant import lms

log = logging.getLogger(__name__)

OVERVIEW_MAX_LENGTH = 2500
ABOUT_ITEM_MAX_LENGTH = 500
COURSE_NAME_MAX_LENGTH = 200
BLOCK_NAME_MAX_LENGTH = 120
MAX_CHAPTERS = 30
MAX_SUBSECTIONS_PER_CHAPTER = 12
CACHE_TIMEOUT = 3600
# An empty overview is usually a transient modulestore failure: retry soon.
EMPTY_CACHE_TIMEOUT = 60

# xmodule/course_metadata_utils.py DEFAULT_START_DATE: the start of a course whose
# team never set one. Never presented as a date.
DEFAULT_START_DATE = datetime(2030, 1, 1, tzinfo=timezone.utc)

_DATE_FIELDS = (
    ("Start", "start"),
    ("End", "end"),
    ("Enrollment start", "enrollment_start"),
    ("Enrollment end", "enrollment_end"),
)


def course_overview(course_key):
    """Public facts about ``course_key`` as text (at most 2500 characters); ``""`` if unavailable.

    Cached per course for an hour (an empty result for a minute).
    """
    cache_key = f"openedx_ai_assistant:course-overview:{course_key}"
    overview = cache.get(cache_key)
    if overview is None:
        overview = _collect(course_key)
        cache.set(cache_key, overview, CACHE_TIMEOUT if overview else EMPTY_CACHE_TIMEOUT)
    return overview


def _collect(course_key):
    try:
        course = lms.get_course(course_key, depth=2)
        lines = [
            _heading(course, course_key),
            _dates(course),
            _about_line(course_key, "short_description", "Description"),
            _about_line(course_key, "instructor", "Instructors"),
            _structure(course),
        ]
    except Exception:  # pylint: disable=broad-except
        # Optional enrichment: never block a question. No exception text is logged.
        log.warning("openedx_ai_assistant course overview unavailable course=%s", course_key)
        return ""
    return "\n".join(line for line in lines if line)[:OVERVIEW_MAX_LENGTH]


def _heading(course, course_key):
    name = _plain_text(course.display_name, COURSE_NAME_MAX_LENGTH) or "(unnamed)"
    heading = f"Course: {name} ({course_key.org} {course_key.course}, run {course_key.run})"
    if course.self_paced:
        heading += " (self-paced)"
    return heading


def _dates(course):
    parts = []
    for label, field_name in _DATE_FIELDS:
        value = getattr(course, field_name)
        if isinstance(value, datetime) and value != DEFAULT_START_DATE:
            parts.append(f"{label}: {value.strftime('%d %b %Y')}")
    return "Dates: " + "; ".join(parts) if parts else ""


def _about_line(course_key, section, label):
    text = _plain_text(lms.get_about_html(course_key, section), ABOUT_ITEM_MAX_LENGTH)
    return f"{label}: {text}" if text else ""


def _structure(course):
    now = datetime.now(timezone.utc)
    lines = []
    for chapter in _public_children(course, now):
        chapter_name = _plain_text(chapter.display_name, BLOCK_NAME_MAX_LENGTH)
        if not chapter_name:
            continue
        subsections = [
            name
            for name in (
                _plain_text(sequential.display_name, BLOCK_NAME_MAX_LENGTH)
                for sequential in _public_children(chapter, now)
            )
            if name
        ][:MAX_SUBSECTIONS_PER_CHAPTER]
        lines.append(f"- {chapter_name}: {'; '.join(subsections)}" if subsections else f"- {chapter_name}")
        if len(lines) == MAX_CHAPTERS:
            break
    return "Course structure:\n" + "\n".join(lines) if lines else ""


def _public_children(block, now):
    """Children of ``block`` shown to every learner at ``now``."""
    return [
        child for child in block.get_children()
        if not (
            child.visible_to_staff_only
            or child.hide_from_toc
            or (isinstance(child.start, datetime) and child.start > now)
            # group_access maps partition ids to group ids; any nonempty list restricts.
            or any((child.group_access or {}).values())
        )
    ]


class _TextExtractor(HTMLParser):
    """Text content of an HTML fragment; ``script``/``style`` content dropped, tags become spaces."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._skipping = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skipping += 1
        self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skipping:
            self._skipping -= 1
        self.parts.append(" ")

    def handle_data(self, data):
        if not self._skipping:
            self.parts.append(data)


def _plain_text(html, max_length):
    """``html`` as one line of plain text, cut to ``max_length`` characters."""
    extractor = _TextExtractor()
    extractor.feed(html or "")
    extractor.close()
    text = re.sub(r"\s+", " ", "".join(extractor.parts)).strip()
    # A tag boundary before punctuation would leave "Smith ," behind.
    text = re.sub(r" ([,.!?;:])", r"\1", text)
    return text[:max_length]

"""Thin adapters for Open edX LMS APIs."""


def get_course_block(course_key):
    """Return the course block resolved through the LMS modulestore."""
    from xmodule.modulestore.django import modulestore

    return modulestore().get_course(course_key)

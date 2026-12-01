"""Per-user, per-course conversation storage.

One ``Conversation`` row per ``(user, course_key)``; its ``Message`` rows are
append-only. ``reset_count`` is the conversation epoch bumped by a reset (see
IMPLEMENTATION_PLAN.md section 5). No API key or course setting is stored.
"""

from django.conf import settings
from django.db import models
from opaque_keys.edx.django.models import CourseKeyField


class Conversation(models.Model):
    """One learner's assistant conversation in one course (its messages are ``Message`` rows).

    .. no_pii:
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    course_key = CourseKeyField(max_length=255, db_index=True)
    reset_count = models.PositiveIntegerField(default=0)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "course_key"], name="openedx_ai_assistant_unique_user_course"
            )
        ]


class Message(models.Model):
    """One stored question (``user``) or answer (``assistant``) of a ``Conversation``.

    .. pii: The learner's free-text questions and the AI answers to them, which can contain personal information.
    .. pii_types: other
    .. pii_retirement: retained
    """

    USER = "user"
    ASSISTANT = "assistant"
    ROLE_CHOICES = [(USER, "user"), (ASSISTANT, "assistant")]

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=16, choices=ROLE_CHOICES)
    content = models.TextField()
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

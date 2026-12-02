"""Per-user, per-course conversation persistence.

Only bounded user/assistant message text is stored here; API keys, provider
URLs, and configuration secrets are never persisted (SPEC section 6 / plan
section 4.1). ``CourseKeyField`` is reached through the ``lms.py`` adapter
seam, the only place edx-platform/opaque-keys model fields are imported.
"""

from django.conf import settings
from django.db import models

from openedx_ai_assistant.lms import CourseKeyField


class Conversation(models.Model):
    """Head row per ``(user, course_key)`` owning the next message sequence."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    course_key = CourseKeyField(max_length=255)
    next_seq = models.PositiveBigIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = (("user", "course_key"),)

    def __str__(self):
        return f"Conversation(user={self.user_id}, course_key={self.course_key})"


class ConversationMessage(models.Model):
    """One bounded message row per ``(user, course_key, seq)``."""

    ROLE_USER = "user"
    ROLE_ASSISTANT = "assistant"
    ROLE_CHOICES = (
        (ROLE_USER, ROLE_USER),
        (ROLE_ASSISTANT, ROLE_ASSISTANT),
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        db_index=True,
    )
    course_key = CourseKeyField(max_length=255)
    seq = models.PositiveBigIntegerField()
    role = models.CharField(max_length=16, choices=ROLE_CHOICES)
    content = models.TextField()
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = (("user", "course_key", "seq"),)
        indexes = [
            models.Index(
                fields=["user", "course_key", "seq"],
                name="oaa_msg_user_course_seq_idx",
            ),
        ]

    def __str__(self):
        return (
            f"ConversationMessage(user={self.user_id}, "
            f"course_key={self.course_key}, seq={self.seq}, role={self.role})"
        )

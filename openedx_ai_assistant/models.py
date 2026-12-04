"""Bounded conversation state scoped to one learner and course."""

from django.conf import settings
from django.db import models

from openedx_ai_assistant import lms


class Conversation(models.Model):
    """A resettable generation of one learner's course conversation."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ai_assistant_conversations",
    )
    course_key = lms.course_key_field()
    generation = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("user", "course_key"),
                name="ai_asst_user_course_uniq",
            )
        ]


class Message(models.Model):
    """One server-approved user or assistant message."""

    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages"
    )
    role = models.CharField(
        max_length=9, choices=(("user", "user"), ("assistant", "assistant"))
    )
    content = models.TextField()
    sequence = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("conversation", "sequence"),
                name="ai_asst_conv_seq_uniq",
            )
        ]
        indexes = [
            models.Index(
                fields=("conversation", "sequence"),
                name="ai_asst_conv_seq_idx",
            )
        ]
        ordering = ("sequence",)

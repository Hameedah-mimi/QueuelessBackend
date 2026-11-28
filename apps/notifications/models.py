from django.conf import settings
from django.db import models


class Notification(models.Model):
    """In-app notification. Push (FCM) / email / SMS delivery hooks into notifications.services."""

    class Kind(models.TextChoices):
        BOOKING = "booking", "Booking"
        REMINDER = "reminder", "Reminder"
        QUEUE = "queue", "Queue"
        REVIEW = "review", "Review"
        SYSTEM = "system", "System"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.SYSTEM)
    title = models.CharField(max_length=160)
    body = models.TextField(blank=True)
    data = models.JSONField(default=dict, blank=True, help_text="Deep-link info, e.g. {'appointment_id': 12}.")
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "is_read"])]

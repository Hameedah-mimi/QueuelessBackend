from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Notification
from .services import notify


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def send_welcome_notification(sender, instance, created, **kwargs):
    if not created or getattr(settings, "TESTING", False):
        return
    if not getattr(instance, "email", ""):
        return

    notify(
        instance,
        Notification.Kind.SYSTEM,
        "Welcome to QueueLess!",
        (
            "Your account has been created successfully. You can now discover services, "
            "book appointments, skip physical queues, and message providers directly."
        ),
        {"type": "welcome"},
    )


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def send_welcome_notification(sender, instance, created, **kwargs):
    if kwargs.get("raw") or not created or getattr(settings, "TESTING", False):
        return
    if not getattr(instance, "email", ""):
        return
    ...
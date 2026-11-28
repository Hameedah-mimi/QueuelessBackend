import logging
import threading

from django.conf import settings
from django.core.mail import send_mail
from django.db import close_old_connections, transaction

from .models import Notification

logger = logging.getLogger(__name__)


def dispatch_push(notification):
    """Push delivery hook; Firebase Cloud Messaging device-token delivery can be added later."""
    logger.debug("push notification queued for user %s: %s", notification.user_id, notification.title)


def dispatch_email(notification_id):
    if not getattr(settings, "EMAIL_NOTIFICATIONS_ENABLED", False):
        return
    backend = getattr(settings, "EMAIL_BACKEND", "").lower()
    if "smtp" in backend and not getattr(settings, "EMAIL_HOST_USER", "").strip():
        logger.info("Skipping SMTP email (EMAIL_HOST_USER is not configured).")
        return

    close_old_connections()
    try:
        notification = Notification.objects.select_related("user").get(pk=notification_id)
        if not notification.user.email:
            return
        send_mail(
            subject=f"QueueLess: {notification.title}",
            message=(
                f"Hello {notification.user.full_name or 'there'},\n\n"
                f"{notification.body or notification.title}\n\n"
                "You can sign in to QueueLess to view the details.\n"
                f"{settings.FRONTEND_URL}"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[notification.user.email],
            fail_silently=False,
        )
    except Exception:
        logger.exception("Could not send QueueLess notification email for notification %s", notification_id)
    finally:
        close_old_connections()


def notify(user, kind, title, body="", data=None):
    """Create an in-app notification and queue email/push delivery after commit."""
    if user is None:
        return None
    notification = Notification.objects.create(
        user=user, kind=kind, title=title, body=body, data=data or {}
    )
    transaction.on_commit(lambda: dispatch_push(notification))
    transaction.on_commit(
        lambda: threading.Thread(
            target=dispatch_email, args=(notification.pk,), daemon=True
        ).start()
    )
    return notification
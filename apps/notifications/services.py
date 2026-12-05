import json
import logging
import os
import threading
import urllib.error
import urllib.request
from email.utils import parseaddr
from html import escape

from django.conf import settings
from django.core.mail import send_mail
from django.db import close_old_connections, transaction

from apps.core.firebase_authentication import _firebase_app
from .models import DeviceToken, Notification

logger = logging.getLogger(__name__)


def _build_email_html(user_name, title, body):
    frontend_url = getattr(settings, "FRONTEND_URL", "http://localhost:5173").rstrip("/")
    safe_name = escape(user_name or "there")
    safe_title = escape(title)
    safe_body = escape(body or title).replace("\n", "<br>")
    return f"""
    <div style="font-family:Inter,Arial,sans-serif;background:#f8fafc;padding:24px;color:#0f172a;">
      <div style="max-width:520px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:16px;overflow:hidden;">
        <div style="background:#102A43;padding:20px 24px;">
          <span style="color:#5eead4;font-size:12px;font-weight:700;letter-spacing:1px;">QUEUELESS</span>
          <h2 style="color:#ffffff;margin:6px 0 0;font-size:20px;">{safe_title}</h2>
        </div>
        <div style="padding:24px;font-size:15px;line-height:1.6;color:#334155;">
          <p style="margin-top:0;">Hello {safe_name},</p>
          <p>{safe_body}</p>
          <div style="margin-top:24px;">
            <a href="{escape(frontend_url)}" style="display:inline-block;background:#0f766e;color:#ffffff;text-decoration:none;font-weight:600;padding:12px 20px;border-radius:10px;">
              Open QueueLess
            </a>
          </div>
        </div>
        <div style="padding:14px 24px;background:#f1f5f9;font-size:12px;color:#64748b;">
          You received this update from QueueLess.
        </div>
      </div>
    </div>
    """


def _send_via_brevo(
    api_key,
    to_email,
    to_name,
    subject,
    text_body,
    html_body,
    reply_to_email=None,
    reply_to_name=None,
):
    sender_name, sender_email = parseaddr(settings.DEFAULT_FROM_EMAIL)
    payload = {
        "sender": {
            "name": sender_name or "QueueLess",
            "email": sender_email or settings.EMAIL_HOST_USER,
        },
        "to": [{"email": to_email, "name": to_name or to_email}],
        "subject": subject,
        "textContent": text_body,
        "htmlContent": html_body,
    }
    if reply_to_email:
        payload["replyTo"] = {
            "email": reply_to_email,
            "name": reply_to_name or reply_to_email,
        }

    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "api-key": api_key,
            "accept": "application/json",
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status >= 400:
                raise RuntimeError(f"Brevo API returned HTTP {resp.status}")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Brevo API HTTP {exc.code}: {detail}") from exc


def send_raw_email(
    *,
    to_email,
    to_name="",
    subject,
    title,
    body,
    reply_to_email=None,
    reply_to_name=None,
):
    if not getattr(settings, "EMAIL_NOTIFICATIONS_ENABLED", False) or not to_email:
        return

    brevo_key = os.environ.get("BREVO_API_KEY", "").strip()
    backend = getattr(settings, "EMAIL_BACKEND", "").lower()
    if not brevo_key and "smtp" in backend and not getattr(settings, "EMAIL_HOST_USER", "").strip():
        logger.info("Skipping SMTP email (neither BREVO_API_KEY nor EMAIL_HOST_USER is configured).")
        return

    text_body = f"Hello {to_name or 'there'},\n\n{body}\n\n{settings.FRONTEND_URL}"
    html_body = _build_email_html(to_name, title, body)

    if brevo_key:
        _send_via_brevo(
            brevo_key,
            to_email,
            to_name,
            subject,
            text_body,
            html_body,
            reply_to_email=reply_to_email,
            reply_to_name=reply_to_name,
        )
    else:
        send_mail(
            subject=subject,
            message=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[to_email],
            html_message=html_body,
            fail_silently=False,
        )


def dispatch_push(notification_id):
    if getattr(settings, "TESTING", False):
        return

    close_old_connections()
    try:
        notification = Notification.objects.get(pk=notification_id)
        tokens = list(
            DeviceToken.objects.filter(
                user_id=notification.user_id,
                is_active=True,
            ).values_list("token", flat=True)
        )
        if not tokens:
            return

        from firebase_admin import messaging

        app = _firebase_app()
        data_payload = {
            str(k): str(v)
            for k, v in (notification.data or {}).items()
            if v is not None
        }
        data_payload["kind"] = str(notification.kind)
        data_payload["notification_id"] = str(notification.pk)

        message = messaging.MulticastMessage(
            notification=messaging.Notification(
                title=notification.title,
                body=notification.body or notification.title,
            ),
            data=data_payload,
            android=messaging.AndroidConfig(
                priority="high",
                notification=messaging.AndroidNotification(
                    channel_id="queueless_high_importance",
                    sound="default",
                ),
            ),
            apns=messaging.APNSConfig(
                payload=messaging.APNSPayload(
                    aps=messaging.Aps(sound="default"),
                ),
            ),
            tokens=tokens,
        )

        batch_response = messaging.send_each_for_multicast(message, app=app)
        invalid_tokens = []
        for idx, resp in enumerate(batch_response.responses):
            if not resp.success and resp.exception is not None:
                code = getattr(resp.exception, "code", "") or ""
                msg = str(resp.exception).lower()
                if (
                    "unregistered" in msg
                    or "not-found" in msg
                    or "invalid" in msg
                    or "registration-token-not-registered" in code.lower()
                ):
                    invalid_tokens.append(tokens[idx])

        if invalid_tokens:
            DeviceToken.objects.filter(token__in=invalid_tokens).update(is_active=False)
    except Exception:
        logger.exception("Could not send FCM push for notification %s", notification_id)
    finally:
        close_old_connections()


def dispatch_email(notification_id):
    if not getattr(settings, "EMAIL_NOTIFICATIONS_ENABLED", False):
        return

    close_old_connections()
    try:
        notification = Notification.objects.select_related("user").get(pk=notification_id)
        if not notification.user.email:
            return

        send_raw_email(
            to_email=notification.user.email,
            to_name=notification.user.full_name or "there",
            subject=f"QueueLess: {notification.title}",
            title=notification.title,
            body=notification.body or notification.title,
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
    transaction.on_commit(
        lambda: threading.Thread(
            target=dispatch_push, args=(notification.pk,), daemon=True
        ).start()
    )
    transaction.on_commit(
        lambda: threading.Thread(
            target=dispatch_email, args=(notification.pk,), daemon=True
        ).start()
    )
    return notification
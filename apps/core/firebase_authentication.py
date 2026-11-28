"""Verify Firebase ID tokens and synchronize the authenticated user into Django."""
import logging
import os

from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

logger = logging.getLogger(__name__)


def _firebase_app():
    try:
        import firebase_admin
        from firebase_admin import credentials
    except ImportError as exc:  # pragma: no cover - depends on deployment setup
        raise AuthenticationFailed("Firebase Admin SDK is not installed on the server.") from exc

    try:
        return firebase_admin.get_app()
    except ValueError:
        credential_path = (
            getattr(settings, "FIREBASE_SERVICE_ACCOUNT_PATH", "")
            or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "")
        ).strip().strip('"').strip("'")
        project_id = (
            getattr(settings, "FIREBASE_PROJECT_ID", "")
            or os.environ.get("FIREBASE_PROJECT_ID", "")
        ).strip()

        if credential_path:
            if not os.path.exists(credential_path):
                raise AuthenticationFailed(
                    f"Firebase service account JSON not found at: {credential_path}"
                )
            cred = credentials.Certificate(credential_path)
            return firebase_admin.initialize_app(
                cred, {"projectId": project_id} if project_id else None
            )

        if not project_id:
            raise AuthenticationFailed(
                "FIREBASE_PROJECT_ID and FIREBASE_SERVICE_ACCOUNT_PATH are not configured on the backend."
            )
        return firebase_admin.initialize_app(options={"projectId": project_id})


class FirebaseAuthentication(BaseAuthentication):
    """Accept `Authorization: Bearer <Firebase ID token>` and sync its user to Django."""

    keyword = b"bearer"

    def authenticate(self, request):
        header = get_authorization_header(request).split()
        if not header:
            return None
        if len(header) != 2 or header[0].lower() != self.keyword:
            return None
        token = header[1].decode("utf-8")

        try:
            from firebase_admin import auth as firebase_auth
            app = _firebase_app()
            decoded = firebase_auth.verify_id_token(
                token, app=app, check_revoked=True, clock_skew_seconds=60
            )
        except AuthenticationFailed:
            raise
        except Exception as exc:
            logger.warning("Firebase token verification failed: %s", exc)
            print("FIREBASE AUTH ERROR:", repr(exc))
            if settings.DEBUG:
                raise AuthenticationFailed(f"Firebase verification failed: {exc}") from exc
            raise AuthenticationFailed("Invalid or expired Firebase ID token.") from exc

        uid = decoded.get("uid")
        email = (decoded.get("email") or "").strip().lower()
        if not uid or not email:
            raise AuthenticationFailed("The Firebase account must include an email address.")

        User = get_user_model()
        display_name = (decoded.get("name") or "").strip() or email.split("@", 1)[0]
        photo_url = decoded.get("picture") or ""
        phone_number = decoded.get("phone_number") or ""
        user = User.objects.filter(firebase_uid=uid).first()
        if user is None:
            user = User.objects.filter(email__iexact=email).first()
            if user is not None and not decoded.get("email_verified", False):
                raise AuthenticationFailed(
                    "Verify your Firebase email before linking this existing QueueLess profile."
                )
        if user is None:
            user = User(email=email, full_name=display_name, firebase_uid=uid)
            user.set_unusable_password()
            user.save()
        else:
            changed = []
            if user.firebase_uid != uid:
                if User.objects.filter(firebase_uid=uid).exclude(pk=user.pk).exists():
                    raise AuthenticationFailed("This Firebase account is already linked to another profile.")
                user.firebase_uid = uid
                changed.append("firebase_uid")
            if user.email.lower() != email:
                if not decoded.get("email_verified", False):
                    raise AuthenticationFailed(
                        "Verify your Firebase email before changing your QueueLess email address."
                    )
                if User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
                    raise AuthenticationFailed("This email is already linked to another QueueLess profile.")
                user.email = email
                changed.append("email")
            if display_name and not user.full_name:
                user.full_name = display_name
                changed.append("full_name")
            if photo_url and not user.avatar_url:
                user.avatar_url = photo_url
                changed.append("avatar_url")
            if phone_number and not user.phone:
                user.phone = phone_number
                changed.append("phone")
            if changed:
                user.save(update_fields=changed + ["updated_at"])

        if not user.is_active:
            raise AuthenticationFailed("This QueueLess account has been deactivated.")
        return (user, decoded)

    def authenticate_header(self, request):
        return "Bearer"
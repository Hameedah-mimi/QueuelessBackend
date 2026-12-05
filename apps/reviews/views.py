import logging
import os
import threading
from decimal import Decimal
from email.utils import parseaddr

from django.conf import settings
from django.db.models import Avg, Count
from rest_framework import generics, mixins, permissions, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.permissions import IsPlatformAdmin
from apps.notifications.models import Notification
from apps.notifications.services import notify, send_raw_email

from .models import ContactMessage, Report, Review
from .serializers import ContactMessageSerializer, ReportSerializer, ReviewSerializer

logger = logging.getLogger(__name__)


def _support_inbox():
    return (
        os.environ.get("SUPPORT_EMAIL", "").strip()
        or parseaddr(getattr(settings, "DEFAULT_FROM_EMAIL", ""))[1]
        or getattr(settings, "EMAIL_HOST_USER", "").strip()
    )


def _refresh_org_rating(organization):
    agg = organization.reviews.aggregate(avg=Avg("rating"), total=Count("id"))
    organization.rating_avg = Decimal(str(round(agg["avg"] or 5.0, 2)))
    organization.rating_count = agg["total"] or 0
    organization.save(update_fields=["rating_avg", "rating_count", "updated_at"])


class ReviewViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = ReviewSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    ordering = ["-created_at"]

    def get_queryset(self):
        qs = Review.objects.select_related("user", "organization")
        org_id = self.request.query_params.get("organization")
        if org_id and org_id != "undefined":
            qs = qs.filter(organization_id=org_id)
        return qs

    def perform_create(self, serializer):
        review = serializer.save(user=self.request.user)
        _refresh_org_rating(review.organization)

    def perform_destroy(self, instance):
        org = instance.organization
        instance.delete()
        _refresh_org_rating(org)

    @action(detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated])
    def helpful(self, request, pk=None):
        review = self.get_object()
        review.helpful_count += 1
        review.save(update_fields=["helpful_count", "updated_at"])
        return Response({"helpful_count": review.helpful_count})


class ReportViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    queryset = Report.objects.select_related("reporter")
    serializer_class = ReportSerializer

    def get_permissions(self):
        if self.action == "create":
            return [permissions.IsAuthenticated()]
        return [IsPlatformAdmin()]

    def perform_create(self, serializer):
        report = serializer.save(reporter=self.request.user, status=Report.Status.PENDING)

        notify(
            self.request.user,
            Notification.Kind.SYSTEM,
            "Report received",
            (
                f"We received your report regarding {report.target_name or report.target_id} "
                f"({report.reason}). Our Trust & Safety team will review it shortly."
            ),
            {"report_id": report.pk, "type": "report"},
        )

        inbox = _support_inbox()
        if inbox and getattr(settings, "EMAIL_NOTIFICATIONS_ENABLED", False):
            def _send():
                try:
                    send_raw_email(
                        to_email=inbox,
                        to_name="QueueLess Trust & Safety",
                        subject=f"[Report #{report.pk}] {report.target_type}: {report.reason}",
                        title=f"New Safety Report #{report.pk}",
                        body=(
                            f"Reporter: {self.request.user.full_name} ({self.request.user.email})\n"
                            f"Target Type: {report.target_type}\n"
                            f"Target ID: {report.target_id}\n"
                            f"Target Name: {report.target_name or 'N/A'}\n"
                            f"Reason: {report.reason}\n\n"
                            f"Details:\n{report.details}"
                        ),
                        reply_to_email=self.request.user.email,
                        reply_to_name=self.request.user.full_name,
                    )
                except Exception:
                    logger.exception("Failed to email report #%s", report.pk)

            threading.Thread(target=_send, daemon=True).start()


class ContactCreateView(generics.CreateAPIView):
    queryset = ContactMessage.objects.all()
    serializer_class = ContactMessageSerializer
    permission_classes = [permissions.AllowAny]

    def perform_create(self, serializer):
        contact = serializer.save()
        inbox = _support_inbox()
        if getattr(settings, "EMAIL_NOTIFICATIONS_ENABLED", False):
            def _send():
                try:
                    if inbox:
                        send_raw_email(
                            to_email=inbox,
                            to_name="QueueLess Support",
                            subject=f"[Contact] {contact.subject}",
                            title=f"New Contact Message: {contact.subject}",
                            body=(
                                f"From: {contact.name} <{contact.email}>\n"
                                f"Subject: {contact.subject}\n\n"
                                f"{contact.message}"
                            ),
                            reply_to_email=contact.email,
                            reply_to_name=contact.name,
                        )
                    send_raw_email(
                        to_email=contact.email,
                        to_name=contact.name,
                        subject="QueueLess: We received your message",
                        title="We received your message",
                        body=(
                            f"Thanks for reaching out about \"{contact.subject}\". "
                            "Our support team has received your message and will reply shortly."
                        ),
                    )
                except Exception:
                    logger.exception("Failed to send contact emails #%s", contact.pk)

            threading.Thread(target=_send, daemon=True).start()
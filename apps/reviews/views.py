import logging
import threading
from decimal import Decimal

from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Avg, Count
from rest_framework import generics, mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.permissions import IsPlatformAdmin

from .models import ContactMessage, Report, Review
from .serializers import ContactMessageSerializer, ReportSerializer, ReviewSerializer

logger = logging.getLogger(__name__)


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
        serializer.save(reporter=self.request.user, status=Report.Status.PENDING)


class ContactCreateView(generics.CreateAPIView):
    queryset = ContactMessage.objects.all()
    serializer_class = ContactMessageSerializer
    permission_classes = [permissions.AllowAny]

    def perform_create(self, serializer):
        contact = serializer.save()
        if getattr(settings, "EMAIL_NOTIFICATIONS_ENABLED", False) and getattr(
            settings, "EMAIL_HOST_USER", ""
        ).strip():
            def _send():
                try:
                    send_mail(
                        subject=f"QueueLess Contact: {contact.subject}",
                        message=(
                            f"From: {contact.name} <{contact.email}>\n\n"
                            f"{contact.message}"
                        ),
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        recipient_list=[settings.EMAIL_HOST_USER],
                        fail_silently=True,
                    )
                except Exception:
                    logger.exception("Failed to forward contact email #%s", contact.pk)

            threading.Thread(target=_send, daemon=True).start()
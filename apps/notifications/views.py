import os
import secrets

from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import DeviceToken, Notification
from .serializers import (
    DeviceTokenSerializer,
    DeviceTokenUnregisterSerializer,
    NotificationSerializer,
)


class NotificationViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = NotificationSerializer
    filterset_fields = ["is_read", "kind"]
    ordering = ["-created_at"]

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)

    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        notification = self.get_object()
        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=["is_read"])
        return Response(self.get_serializer(notification).data)

    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        updated = self.get_queryset().filter(is_read=False).update(is_read=True)
        return Response({"updated": updated})

    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        return Response({"unread": self.get_queryset().filter(is_read=False).count()})

    @action(detail=False, methods=["post"], url_path="devices")
    def register_device(self, request):
        serializer = DeviceTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = serializer.validated_data["token"]
        platform = serializer.validated_data["platform"]

        DeviceToken.objects.update_or_create(
            token=token,
            defaults={
                "user": request.user,
                "platform": platform,
                "is_active": True,
            },
        )
        return Response({"registered": True}, status=status.HTTP_200_OK)

    @action(detail=False, methods=["post"], url_path="devices/unregister")
    def unregister_device(self, request):
        serializer = DeviceTokenUnregisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        DeviceToken.objects.filter(
            user=request.user,
            token=serializer.validated_data["token"],
        ).update(is_active=False)
        return Response({"unregistered": True}, status=status.HTTP_200_OK)


class ReminderCronView(APIView):
    """POST /api/v1/notifications/cron/reminders/ — trigger upcoming appointment reminders."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        expected = os.environ.get("CRON_SECRET", "").strip()
        provided = (request.headers.get("X-Cron-Secret") or "").strip()
        if not expected or not secrets.compare_digest(provided, expected):
            return Response({"detail": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        from apps.appointments.services import send_upcoming_reminders

        sent = send_upcoming_reminders(minutes_ahead=60)
        return Response({"reminders_sent": sent})
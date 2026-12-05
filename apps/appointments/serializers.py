from datetime import timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from rest_framework import serializers

from apps.organizations.models import Organization, Service, Worker

from . import state
from .models import Appointment, AppointmentMessage, AppointmentStatusHistory
from .services import resolve_role

User = get_user_model()


class OrgMiniSerializer(serializers.ModelSerializer):
    location = serializers.CharField(read_only=True)
    image = serializers.SerializerMethodField()

    class Meta:
        model = Organization
        fields = (
            "id",
            "name",
            "slug",
            "logo_url",
            "cover_url",
            "image",
            "address",
            "city",
            "location",
            "phone",
            "cancellation_deadline_hours",
        )

    def get_image(self, obj):
        return obj.cover_url or obj.logo_url or ""


class ServiceMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = ("id", "name", "price", "duration_minutes")


class WorkerMiniSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="name", read_only=True)

    class Meta:
        model = Worker
        fields = ("id", "name", "full_name", "role_title", "photo_url")


class AppointmentSerializer(serializers.ModelSerializer):
    organization = OrgMiniSerializer(read_only=True)
    service = ServiceMiniSerializer(read_only=True)
    worker = WorkerMiniSerializer(read_only=True, allow_null=True)
    customer = serializers.SerializerMethodField()
    allowed_actions = serializers.SerializerMethodField()
    cancel_deadline = serializers.SerializerMethodField()

    organization_name = serializers.CharField(source="organization.name", read_only=True)
    service_name = serializers.CharField(source="service.name", read_only=True)
    worker_name = serializers.SerializerMethodField()
    customer_name = serializers.CharField(source="customer.full_name", read_only=True)
    duration = serializers.IntegerField(source="duration_minutes", read_only=True)
    date = serializers.SerializerMethodField()
    time = serializers.SerializerMethodField()

    class Meta:
        model = Appointment
        fields = (
            "id",
            "organization",
            "organization_name",
            "service",
            "service_name",
            "worker",
            "worker_name",
            "customer",
            "customer_name",
            "start_at",
            "end_at",
            "date",
            "time",
            "status",
            "notes",
            "price",
            "worker_selection_fee",
            "duration_minutes",
            "duration",
            "cancel_reason",
            "cancelled_at",
            "checked_in_at",
            "started_at",
            "completed_at",
            "allowed_actions",
            "cancel_deadline",
            "created_at",
        )
        read_only_fields = fields

    def _user(self):
        return self.context["request"].user

    def _local_start(self, obj):
        try:
            tz = ZoneInfo(obj.organization.timezone or "Africa/Lagos")
            return obj.start_at.astimezone(tz)
        except Exception:
            return obj.start_at

    def get_worker_name(self, obj):
        return obj.worker.name if obj.worker else "Assigned Specialist"

    def get_date(self, obj):
        return self._local_start(obj).strftime("%Y-%m-%d")

    def get_time(self, obj):
        return self._local_start(obj).strftime("%I:%M %p")

    def get_customer(self, obj):
        data = {"id": obj.customer_id, "full_name": obj.customer.full_name}
        relation = resolve_role(obj, self._user())
        if relation != "worker":
            data.update({"phone": obj.customer.phone, "email": obj.customer.email})
        return data

    def get_allowed_actions(self, obj):
        role = resolve_role(obj, self._user())
        return state.allowed_actions(obj.status, role) if role else []

    def get_cancel_deadline(self, obj):
        return obj.start_at - timedelta(hours=obj.organization.cancellation_deadline_hours)


class BookingSerializer(serializers.Serializer):
    service = serializers.PrimaryKeyRelatedField(queryset=Service.objects.select_related("organization"))
    worker = serializers.PrimaryKeyRelatedField(queryset=Worker.objects.all(), required=False, allow_null=True)
    start_at = serializers.DateTimeField()
    notes = serializers.CharField(required=False, allow_blank=True, max_length=500)


class RescheduleSerializer(serializers.Serializer):
    start_at = serializers.DateTimeField()
    worker = serializers.PrimaryKeyRelatedField(queryset=Worker.objects.all(), required=False, allow_null=True)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=255)


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=255)


class AvailabilityQuerySerializer(serializers.Serializer):
    date = serializers.DateField()
    worker = serializers.IntegerField(required=False)


class StatusHistorySerializer(serializers.ModelSerializer):
    changed_by = serializers.CharField(source="changed_by.full_name", default=None, read_only=True)

    class Meta:
        model = AppointmentStatusHistory
        fields = ("id", "from_status", "to_status", "changed_by", "note", "created_at")


class AppointmentMessageSerializer(serializers.ModelSerializer):
    sender_name = serializers.CharField(source="sender.full_name", read_only=True)
    sender_role = serializers.SerializerMethodField()

    class Meta:
        model = AppointmentMessage
        fields = ("id", "appointment", "sender", "sender_name", "sender_role", "body", "created_at")
        read_only_fields = fields

    def get_sender_role(self, obj):
        return "customer" if obj.sender_id == obj.appointment.customer_id else "provider"


class AppointmentMessageCreateSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=2000, trim_whitespace=True)
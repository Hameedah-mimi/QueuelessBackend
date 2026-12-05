from django.shortcuts import get_object_or_404
from django.db.models import Q
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.organizations.models import Service, Worker
from .filters import AppointmentFilter
from .models import Appointment
from .serializers import (
    AppointmentSerializer, AvailabilityQuerySerializer, BookingSerializer,
    ReasonSerializer, RescheduleSerializer, StatusHistorySerializer,
)
from .services import available_slots, book_appointment, change_status, reschedule_appointment


class AvailabilityView(APIView):
    """GET /services/{id}/availability/?date=YYYY-MM-DD[&worker=ID] - open slots for booking."""

    permission_classes = [AllowAny]

    def get(self, request, pk):
        service = get_object_or_404(Service.objects.select_related("organization"), pk=pk, is_active=True, organization__is_published=True)
        query = AvailabilityQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        worker = None
        if query.validated_data.get("worker"):
            worker = get_object_or_404(Worker, pk=query.validated_data["worker"], organization=service.organization, is_active=True)
        slots = available_slots(service, query.validated_data["date"], worker)
        return Response({
            "service_id": service.id,
            "date": query.validated_data["date"],
            "timezone": service.organization.timezone,
            "duration_minutes": service.duration_minutes,
            "slots": slots,
        })


class AppointmentViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Appointments visible to the caller: customers see their own, managers their organization's, workers their own."""

    serializer_class = AppointmentSerializer
    filterset_class = AppointmentFilter
    ordering_fields = ["start_at", "created_at"]
    ordering = ["-start_at"]
    search_fields = ["customer__full_name", "service__name", "worker__name"]

    @property
    def throttle_scope(self):
        # rate-limit only requests that change data; reading the list is not throttled by the "booking" scope
        request = getattr(self, "request", None)
        return "booking" if request is not None and request.method not in ("GET", "HEAD", "OPTIONS") else None

    def get_queryset(self):
        user = self.request.user
        qs = Appointment.objects.select_related("organization", "service", "worker", "customer")
        scope = (self.request.query_params.get("scope") or "").strip().lower()
        org_id = (self.request.query_params.get("organization_id") or "").strip()

        if scope in ("personal", "customer"):
            return qs.filter(customer=user)

        if scope in ("organization", "org", "org_manager"):
            if user.is_superuser or user.is_staff or user.role == "admin":
                org_qs = qs
            else:
                org_qs = qs.filter(
                    Q(organization__owner=user) | Q(organization__members__user=user)
                )
            if org_id and org_id.isdigit():
                org_qs = org_qs.filter(organization_id=int(org_id))
            return org_qs.distinct()

        if scope == "worker":
            return qs.filter(worker__user=user).distinct()

        if user.is_superuser or user.is_staff or user.role == "admin":
            return qs
        return qs.filter(
            Q(customer=user) | Q(organization__owner=user) |
            Q(organization__members__user=user) | Q(worker__user=user)
        ).distinct()

    def get_permissions(self):
        if self.action == "create":
            return [IsAuthenticated()]
        return [IsAuthenticated()]

    def create(self, request, *args, **kwargs):
        serializer = BookingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        appointment = book_appointment(customer=request.user, **serializer.validated_data)
        return Response(self._render(appointment), status=status.HTTP_201_CREATED)

    def _render(self, appointment):
        return AppointmentSerializer(appointment, context=self.get_serializer_context()).data

    def _act(self, request, action_name):
        appointment = self.get_object()  # 404 for appointments the caller has no relation to
        reason = ReasonSerializer(data=request.data)
        reason.is_valid(raise_exception=True)
        updated = change_status(appointment.pk, action_name, request.user, reason=reason.validated_data.get("reason", ""))
        return Response(self._render(updated))

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        return self._act(request, "confirm")

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._act(request, "reject")

    @action(detail=True, methods=["post"], url_path="check-in")
    def check_in(self, request, pk=None):
        return self._act(request, "check_in")

    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        return self._act(request, "start")

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        return self._act(request, "complete")

    @action(detail=True, methods=["post"], url_path="no-show")
    def no_show(self, request, pk=None):
        return self._act(request, "no_show")

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self._act(request, "cancel")

    @action(detail=True, methods=["post"])
    def reschedule(self, request, pk=None):
        appointment = self.get_object()
        serializer = RescheduleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        updated = reschedule_appointment(appointment.pk, request.user, data["start_at"], new_worker=data.get("worker"), reason=data.get("reason", ""))
        return Response(self._render(updated))

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        appointment = self.get_object()
        return Response(StatusHistorySerializer(appointment.history.select_related("changed_by"), many=True).data)

    @action(detail=True, methods=["get", "post"])
    def messages(self, request, pk=None):
        appointment = self.get_object()
        if request.method == "GET":
            msgs = appointment.messages.select_related("sender", "appointment")
            return Response(AppointmentMessageSerializer(msgs, many=True).data)

        serializer = AppointmentMessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        msg = send_appointment_message(
            appointment.pk,
            request.user,
            serializer.validated_data["body"],
        )
        return Response(AppointmentMessageSerializer(msg).data, status=status.HTTP_201_CREATED)
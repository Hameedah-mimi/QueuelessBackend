"""Endpoints for organization managers. Every queryset is scoped to the caller's own organizations."""
from django.db.models import Q
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core import audit
from apps.core.exceptions import DomainError
from apps.core.permissions import IsOrgManager

from .models import (
    AvailabilityBlock,
    OperatingHour,
    Organization,
    OrganizationImage,
    Service,
    Worker,
    WorkerSchedule,
)
from .serializers import (
    AvailabilityBlockSerializer,
    OperatingHourSerializer,
    OrganizationImageManageSerializer,
    OrganizationManageSerializer,
    ServiceSerializer,
    WorkerScheduleSerializer,
    WorkerSerializer,
)
from .services import publish_problems


class ManagerViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsOrgManager]
    owner_lookup = None

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser or self.request.user.is_staff or self.request.user.role == "admin":
            return queryset

        owner_lookup = self.owner_lookup
        if owner_lookup is None:
            owner_lookup = "owner" if queryset.model is Organization else "organization__owner"
        if owner_lookup.endswith("__owner"):
            prefix = owner_lookup[:-len("owner")]  # keeps trailing "__", e.g. "organization__"
        elif owner_lookup == "owner":
            prefix = ""
        else:
            return queryset.filter(**{owner_lookup: self.request.user})

        member_user_lookup = f"{prefix}members__user"
        member_role_lookup = f"{prefix}members__role__in"
        return queryset.filter(
            Q(**{owner_lookup: self.request.user})
            | Q(**{member_user_lookup: self.request.user, member_role_lookup: ("owner", "manager")})
        ).distinct()


class ManageOrganizationViewSet(ManagerViewSet):
    queryset = Organization.objects.all()
    serializer_class = OrganizationManageSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    owner_lookup = "owner"
    filterset_fields = ["is_published", "verification_status"]

    def get_permissions(self):
        if self.action == "create":
            return [IsAuthenticated()]
        return super().get_permissions()

    def perform_create(self, serializer):
        org = serializer.save(owner=self.request.user)
        audit.record(self.request.user, "organization.created", org, request=self.request)

    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        org = self.get_object()
        problems = publish_problems(org)
        if problems:
            raise DomainError(
                "This organization is not ready to be published yet.",
                code="not_ready",
                details={"problems": problems},
            )
        org.is_published = True
        org.save(update_fields=["is_published", "updated_at"])
        audit.record(request.user, "organization.published", org, request=request)
        return Response(self.get_serializer(org).data)

    @action(detail=True, methods=["post"])
    def unpublish(self, request, pk=None):
        org = self.get_object()
        org.is_published = False
        org.save(update_fields=["is_published", "updated_at"])
        audit.record(request.user, "organization.unpublished", org, request=request)
        return Response(self.get_serializer(org).data)

    @action(detail=True, methods=["post"], url_path="submit-verification")
    def submit_verification(self, request, pk=None):
        org = self.get_object()
        if org.verification_status == Organization.Verification.VERIFIED:
            raise DomainError("This organization is already verified.", code="already_verified", status_code=409)
        org.verification_status = Organization.Verification.PENDING
        org.save(update_fields=["verification_status", "updated_at"])
        audit.record(request.user, "organization.verification_submitted", org, request=request)
        return Response(self.get_serializer(org).data)


class ManageServiceViewSet(ManagerViewSet):
    queryset = Service.objects.select_related("organization")
    serializer_class = ServiceSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filterset_fields = ["organization", "is_active"]
    search_fields = ["name"]

    def perform_create(self, serializer):
        organization_id = self.request.data.get("organization")
        organizations = Organization.objects.filter(
            Q(owner=self.request.user)
            | Q(members__user=self.request.user, members__role__in=("owner", "manager"))
        ).distinct()
        organization = (
            organizations.filter(pk=organization_id).first()
            if organization_id
            else organizations.first()
        )
        if organization is None:
            raise DomainError(
                "Create an organization before adding services.",
                code="organization_required",
                status_code=400,
            )
        service = serializer.save(organization=organization)
        primary_worker = Worker.objects.filter(organization=organization, user=organization.owner).first()
        if primary_worker:
            primary_worker.services.add(service)


class ManageWorkerViewSet(ManagerViewSet):
    queryset = Worker.objects.select_related("organization").prefetch_related("services")
    serializer_class = WorkerSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filterset_fields = ["organization", "is_active"]
    search_fields = ["name", "role_title"]


class ManageWorkerScheduleViewSet(ManagerViewSet):
    queryset = WorkerSchedule.objects.select_related("worker")
    serializer_class = WorkerScheduleSerializer
    owner_lookup = "worker__organization__owner"
    filterset_fields = ["worker", "weekday"]


class ManageAvailabilityBlockViewSet(ManagerViewSet):
    queryset = AvailabilityBlock.objects.select_related("worker")
    serializer_class = AvailabilityBlockSerializer
    owner_lookup = "worker__organization__owner"
    filterset_fields = ["worker"]


class ManageOperatingHourViewSet(ManagerViewSet):
    queryset = OperatingHour.objects.all()
    serializer_class = OperatingHourSerializer
    filterset_fields = ["organization", "weekday"]


class ManageImageViewSet(ManagerViewSet):
    queryset = OrganizationImage.objects.all()
    serializer_class = OrganizationImageManageSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filterset_fields = ["organization"]
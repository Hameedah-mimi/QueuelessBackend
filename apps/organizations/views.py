"""Public (customer-facing) organization endpoints."""
from django.db.models import Min, Q
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.core.permissions import IsCustomer

from .filters import OrganizationFilter
from .models import Category, Favourite, Organization, Service
from .serializers import (
    CategorySerializer,
    OrganizationDetailSerializer,
    OrganizationListSerializer,
    ServicePublicSerializer,
    WorkerPublicSerializer,
)


class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Category.objects.filter(is_active=True)
    serializer_class = CategorySerializer
    permission_classes = [AllowAny]
    pagination_class = None


class OrganizationViewSet(viewsets.ReadOnlyModelViewSet):
    """Discover organizations. Only published organizations are visible."""

    permission_classes = [AllowAny]
    filterset_class = OrganizationFilter
    search_fields = ["name", "description", "city", "services__name"]
    ordering_fields = ["rating_avg", "name", "starting_price", "created_at"]
    ordering = ["-rating_avg", "name"]

    def get_queryset(self):
        return (
            Organization.objects.filter(is_published=True)
            .select_related("category")
            .annotate(starting_price=Min("services__price", filter=Q(services__is_active=True)))
            .prefetch_related("images")
        )

    def get_serializer_class(self):
        return OrganizationDetailSerializer if self.action == "retrieve" else OrganizationListSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        user = self.request.user
        if user.is_authenticated:
            context["favourite_ids"] = set(
                Favourite.objects.filter(user=user).values_list("organization_id", flat=True)
            )
        return context

    @action(detail=True, methods=["post", "delete"], permission_classes=[IsAuthenticated, IsCustomer])
    def favourite(self, request, pk=None):
        org = self.get_object()
        if request.method == "POST":
            Favourite.objects.get_or_create(user=request.user, organization=org)
            return Response({"is_favourite": True})
        Favourite.objects.filter(user=request.user, organization=org).delete()
        return Response({"is_favourite": False})

    @action(detail=False, methods=["get"], permission_classes=[IsAuthenticated, IsCustomer])
    def favourites(self, request):
        ids = Favourite.objects.filter(user=request.user).values_list("organization_id", flat=True)
        queryset = self.filter_queryset(self.get_queryset().filter(id__in=ids))
        page = self.paginate_queryset(queryset)
        serializer = OrganizationListSerializer(
            page if page is not None else queryset,
            many=True,
            context={**self.get_serializer_context()}
        )
        return self.get_paginated_response(serializer.data) if page is not None else Response(serializer.data)


class ServicePublicViewSet(viewsets.ReadOnlyModelViewSet):
    """Public customer viewing of active services."""
    queryset = Service.objects.filter(is_active=True, organization__is_published=True)
    serializer_class = ServicePublicSerializer
    permission_classes = [AllowAny]
    filterset_fields = ["organization"]
    search_fields = ["name", "description"]
    ordering_fields = ["price", "duration_minutes", "name"]

    @action(detail=True, methods=["get"])
    def workers(self, request, pk=None):
        service = self.get_object()
        workers = service.workers.filter(is_active=True, organization=service.organization)
        return Response(WorkerPublicSerializer(workers, many=True).data)
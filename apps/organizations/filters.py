import django_filters
from django.db.models import Q

from .models import Organization


class OrganizationFilter(django_filters.FilterSet):
    category = django_filters.CharFilter(field_name="category__slug")
    city = django_filters.CharFilter(field_name="city", lookup_expr="iexact")
    min_rating = django_filters.NumberFilter(field_name="rating_avg", lookup_expr="gte")
    max_price = django_filters.NumberFilter(method="filter_max_price")
    min_price = django_filters.NumberFilter(method="filter_min_price")
    service = django_filters.CharFilter(method="filter_service", help_text="Matches organizations offering a service whose name contains this text.")
    verified = django_filters.BooleanFilter(method="filter_verified")

    class Meta:
        model = Organization
        fields = ["category", "city", "min_rating", "accepts_walk_ins"]

    def filter_service(self, qs, name, value):
        return qs.filter(services__is_active=True, services__name__icontains=value).distinct()

    def filter_max_price(self, qs, name, value):
        return qs.filter(services__is_active=True, services__price__lte=value).distinct()

    def filter_min_price(self, qs, name, value):
        return qs.filter(services__is_active=True, services__price__gte=value).distinct()

    def filter_verified(self, qs, name, value):
        status = Organization.Verification.VERIFIED
        return qs.filter(verification_status=status) if value else qs.exclude(verification_status=status)

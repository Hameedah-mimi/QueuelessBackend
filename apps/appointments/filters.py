import django_filters

from .models import Appointment


class StatusInFilter(django_filters.BaseInFilter, django_filters.CharFilter):
    pass


class AppointmentFilter(django_filters.FilterSet):
    status = StatusInFilter(field_name="status", lookup_expr="in", help_text="Comma-separated, e.g. pending,confirmed")
    date = django_filters.DateFilter(field_name="start_at", lookup_expr="date")
    date_from = django_filters.DateFilter(field_name="start_at", lookup_expr="date__gte")
    date_to = django_filters.DateFilter(field_name="start_at", lookup_expr="date__lte")
    upcoming = django_filters.BooleanFilter(method="filter_upcoming")

    class Meta:
        model = Appointment
        fields = ["organization", "worker", "service"]

    def filter_upcoming(self, qs, name, value):
        from django.utils import timezone

        now = timezone.now()
        return qs.filter(start_at__gte=now) if value else qs.filter(start_at__lt=now)

from django.contrib import admin

from .models import Appointment, AppointmentStatusHistory


class HistoryInline(admin.TabularInline):
    model = AppointmentStatusHistory
    extra = 0
    readonly_fields = ("from_status", "to_status", "changed_by", "note", "created_at")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("id", "start_at", "organization", "service", "worker", "customer", "status")
    list_filter = ("status", "organization")
    search_fields = ("customer__email", "customer__full_name", "service__name")
    date_hierarchy = "start_at"
    inlines = [HistoryInline]

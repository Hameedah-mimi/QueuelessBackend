from django.contrib import admin, messages

from apps.core import audit

from .models import (
    AvailabilityBlock,
    Category,
    Favourite,
    OperatingHour,
    Organization,
    OrganizationImage,
    Service,
    Worker,
    WorkerSchedule,
)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "icon", "is_active")
    prepopulated_fields = {"slug": ("name",)}


class ImageInline(admin.TabularInline):
    model = OrganizationImage
    extra = 0


class HourInline(admin.TabularInline):
    model = OperatingHour
    extra = 0


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "city", "category", "verification_status", "is_published", "rating_avg")
    list_filter = ("verification_status", "is_published", "category", "city")
    search_fields = ("name", "owner__email", "city")
    inlines = [HourInline, ImageInline]
    actions = ["mark_verified", "mark_rejected", "force_unpublish"]

    def _set(self, request, queryset, status, action):
        for org in queryset:
            org.verification_status = status
            org.save(update_fields=["verification_status", "updated_at"])
            audit.record(request.user, action, org, request=request)
        self.message_user(request, f"{queryset.count()} organization(s) updated.", messages.SUCCESS)

    @admin.action(description="Mark selected as verified")
    def mark_verified(self, request, queryset):
        self._set(request, queryset, Organization.Verification.VERIFIED, "organization.verified")

    @admin.action(description="Mark selected as rejected")
    def mark_rejected(self, request, queryset):
        self._set(request, queryset, Organization.Verification.REJECTED, "organization.rejected")

    @admin.action(description="Unpublish selected (moderation)")
    def force_unpublish(self, request, queryset):
        for org in queryset:
            org.is_published = False
            org.save(update_fields=["is_published", "updated_at"])
            audit.record(request.user, "organization.force_unpublished", org, request=request)
        self.message_user(request, "Unpublished.", messages.WARNING)


class ScheduleInline(admin.TabularInline):
    model = WorkerSchedule
    extra = 0


@admin.register(Worker)
class WorkerAdmin(admin.ModelAdmin):
    list_display = ("name", "organization", "role_title", "is_active")
    list_filter = ("is_active", "organization")
    search_fields = ("name", "organization__name")
    inlines = [ScheduleInline]


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ("name", "organization", "price", "duration_minutes", "is_active")
    list_filter = ("is_active", "organization")
    search_fields = ("name", "organization__name")


admin.site.register(AvailabilityBlock)
admin.site.register(Favourite)

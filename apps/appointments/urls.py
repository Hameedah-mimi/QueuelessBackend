from django.urls import path
from rest_framework.routers import SimpleRouter

from .dashboard import OrgDashboardView
from .views import AppointmentViewSet, AvailabilityView

router = SimpleRouter()
router.register("appointments", AppointmentViewSet, basename="appointment")

urlpatterns = [
    path("services/<int:pk>/availability/", AvailabilityView.as_view(), name="service-availability"),
    path("manage/dashboard/", OrgDashboardView.as_view(), name="manage-dashboard"),
] + router.urls

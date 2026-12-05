from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import NotificationViewSet, ReminderCronView

router = SimpleRouter()
router.register("notifications", NotificationViewSet, basename="notification")

urlpatterns = router.urls + [
    path("notifications/cron/reminders/", ReminderCronView.as_view(), name="notification-cron-reminders"),
]
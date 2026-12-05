from django.urls import path
from rest_framework.routers import DefaultRouter

from . import manage_views, views, chat_view as chat_views

router = DefaultRouter()

# Public (customer-facing)
router.register(r"categories", views.CategoryViewSet, basename="category")
router.register(r"organizations", views.OrganizationViewSet, basename="organization")
router.register(r"services", views.ServicePublicViewSet, basename="service")

# Organization manager full CRUD endpoints
router.register(r"manage/organizations", manage_views.ManageOrganizationViewSet, basename="manage-organization")
router.register(r"manage/services", manage_views.ManageServiceViewSet, basename="manage-service")
router.register(r"manage/workers", manage_views.ManageWorkerViewSet, basename="manage-worker")
router.register(r"manage/schedules", manage_views.ManageWorkerScheduleViewSet, basename="manage-schedule")
router.register(r"manage/blocks", manage_views.ManageAvailabilityBlockViewSet, basename="manage-block")
router.register(r"manage/operating-hours", manage_views.ManageOperatingHourViewSet, basename="manage-operating-hour")
router.register(r"manage/images", manage_views.ManageImageViewSet, basename="manage-image")

urlpatterns = list(router.urls) + [
    # In-App Chatbox APIs
    path("chat/conversations/", chat_views.ConversationListView.as_view(), name="chat-conversations"),
    path("chat/conversations/start/", chat_views.StartConversationView.as_view(), name="chat-start"),
    path("chat/conversations/<int:pk>/messages/", chat_views.ConversationMessagesView.as_view(), name="chat-messages"),
    path("chat/conversations/<int:pk>/send/", chat_views.SendMessageView.as_view(), name="chat-send"),
    path("chat/booked-customers/", chat_views.BookedCustomersView.as_view(), name="chat-booked-customers"),
]
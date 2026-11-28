from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import ContactCreateView, ReportViewSet, ReviewViewSet

router = SimpleRouter()
router.register("reviews", ReviewViewSet, basename="review")
router.register("reports", ReportViewSet, basename="report")

urlpatterns = router.urls + [
    path("contact/", ContactCreateView.as_view(), name="contact-submit"),
]
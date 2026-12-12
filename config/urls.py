from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from django.views.static import serve

from apps.core.views import api_home, health_check

admin.site.site_header = "QueueLess Administration"
admin.site.site_title = "QueueLess Admin"
admin.site.index_title = "Platform Control Center"

urlpatterns = [
    path("", api_home, name="api-home"),
    path("health/", health_check, name="health-check"),
    path("favicon.ico", lambda r: HttpResponse(status=204)),
    path("admin/", admin.site.urls),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.organizations.urls")),
    path("api/v1/", include("apps.appointments.urls")),
    path("api/v1/", include("apps.notifications.urls")),
    path("api/v1/", include("apps.reviews.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]

handler404 = "apps.core.views.custom_404"

if settings.DEBUG:
   urlpatterns += [
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
]
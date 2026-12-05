from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone


def api_home(request):
    now = timezone.localtime(timezone.now())
    context = {
        "env_label": "Development" if settings.DEBUG else "Production",
        "timezone_name": settings.TIME_ZONE,
        "server_time": now.strftime("%d %b %Y · %I:%M %p"),
        "frontend_url": getattr(settings, "FRONTEND_URL", ""),
    }
    return render(request, "core/api_home.html", context)


def health_check(request):
    return JsonResponse(
        {
            "status": "ok",
            "service": "QueueLess API",
            "version": "1.0.0",
            "timestamp": timezone.now().isoformat(),
        }
    )


def custom_404(request, exception=None):
    if request.path.startswith("/api/"):
        return JsonResponse(
            {"detail": "Not found.", "path": request.path},
            status=404,
        )
    return render(request, "core/404.html", status=404)
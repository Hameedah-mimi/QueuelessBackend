from datetime import timedelta

from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsOrgManager
from apps.organizations.models import Organization

from . import engine, state
from .models import Appointment
from .serializers import AppointmentSerializer
from .services import org_tz


class OrgDashboardView(APIView):
    """GET /manage/dashboard/[?organization=ID] - the numbers behind the organization's home screen."""

    permission_classes = [IsAuthenticated, IsOrgManager]

    def get(self, request):
        orgs = Organization.objects.filter(owner=request.user)
        org_id = request.query_params.get("organization")
        org = get_object_or_404(orgs, pk=org_id) if org_id else orgs.first()
        if org is None:
            return Response({"organization": None, "detail": "Create an organization first."})

        tz = org_tz(org)
        now = timezone.now()
        today = now.astimezone(tz).date()
        day_start, day_end = engine.day_bounds(today, tz)
        appointments = Appointment.objects.filter(organization=org)
        today_qs = appointments.filter(start_at__gte=day_start, start_at__lt=day_end)

        by_status = {row["status"]: row["n"] for row in today_qs.values("status").annotate(n=Count("id"))}
        finished = appointments.filter(start_at__gte=now - timedelta(days=30), start_at__lt=now,
                                       status__in=[state.COMPLETED, state.NO_SHOW])
        completed_30d = finished.filter(status=state.COMPLETED).count()
        no_show_30d = finished.filter(status=state.NO_SHOW).count()

        return Response({
            "organization": {"id": org.id, "name": org.name, "timezone": org.timezone},
            "date": today,
            "today": {
                "total": today_qs.exclude(status__in=[state.CANCELLED, state.REJECTED]).count(),
                "by_status": by_status,
            },
            "pending_requests": appointments.filter(status=state.PENDING).count(),
            "upcoming_7_days": appointments.filter(
                start_at__gte=now, start_at__lt=now + timedelta(days=7), status__in=state.BLOCKING_STATUSES
            ).count(),
            "cancellations_last_7_days": appointments.filter(status=state.CANCELLED, cancelled_at__gte=now - timedelta(days=7)).count(),
            "completed_last_30_days": completed_30d,
            "no_show_rate_last_30_days": round(no_show_30d / (completed_30d + no_show_30d), 4) if (completed_30d + no_show_30d) else 0,
            "todays_appointments": AppointmentSerializer(
                today_qs.select_related("organization", "service", "worker", "customer").order_by("start_at"),
                many=True, context={"request": request},
            ).data,
        })

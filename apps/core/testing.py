"""Helpers shared by the test suites."""
from datetime import datetime, time, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from django.utils import timezone

from apps.accounts.models import User
from apps.organizations.models import (
    OperatingHour,
    Organization,
    Service,
    Worker,
    WorkerSchedule,
    WorkerService,
)

PASSWORD = "Str0ng-Test-Pass!"
LAGOS = ZoneInfo("Africa/Lagos")


def make_user(email, role="customer", **extra):
    extra.setdefault("full_name", email.split("@")[0].title())
    return User.objects.create_user(email=email, password=PASSWORD, role=role, **extra)


def future_day(weekday=0, min_days=3):
    """The first date with the given weekday that is at least `min_days` from today (local time)."""
    day = timezone.localdate() + timedelta(days=min_days)
    while day.weekday() != weekday:
        day += timedelta(days=1)
    return day


def slot_at(day, hour, minute=0):
    return datetime.combine(day, time(hour, minute), tzinfo=LAGOS)


def make_bookable_org(**org_overrides):
    """A published organization with one service (90 min), one worker (09:00-18:00, break 12:30-13:30), open 08:00-20:00."""
    owner = make_user("owner@example.com", "org_manager")
    fields = dict(owner=owner, name="Glow Beauty Salon", description="Salon", address="12 Admiralty Way", city="Lagos",
                  is_published=True, min_notice_minutes=60, cancellation_deadline_hours=2)
    fields.update(org_overrides)
    org = Organization.objects.create(**fields)
    for weekday in range(7):
        OperatingHour.objects.create(organization=org, weekday=weekday, open_time=time(8), close_time=time(20))
    service = Service.objects.create(organization=org, name="Braiding", price=20000, duration_minutes=90)
    worker_user = make_user("sarah@example.com", "worker", full_name="Sarah Johnson")
    worker = Worker.objects.create(organization=org, user=worker_user, name="Sarah Johnson", role_title="Senior Stylist")
    WorkerService.objects.create(worker=worker, service=service)
    for weekday in range(7):
        WorkerSchedule.objects.create(worker=worker, weekday=weekday, start_time=time(9), end_time=time(18),
                                      break_start=time(12, 30), break_end=time(13, 30))
    return SimpleNamespace(owner=owner, org=org, service=service, worker=worker, worker_user=worker_user)

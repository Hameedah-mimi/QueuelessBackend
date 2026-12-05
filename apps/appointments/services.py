"""Booking logic. Views stay thin; every rule about who may book, when, and what changes lives here."""
from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone

from apps.core.exceptions import DomainError
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.organizations.models import Worker

from . import engine, state
from .models import Appointment, AppointmentMessage, AppointmentStatusHistory

PAST_TENSE = {
    "confirm": "confirmed", "reject": "rejected", "check_in": "checked in", "start": "started",
    "complete": "completed", "no_show": "marked as no-show", "cancel": "cancelled", "reschedule": "rescheduled",
}


# ------------------------------------------------------------------ availability
def org_tz(org):
    return ZoneInfo(org.timezone)


def eligible_workers(service):
    """Active workers of the organization who are assigned to this service."""
    return Worker.objects.filter(organization_id=service.organization_id, is_active=True, services=service).order_by("id")


def slots_for_worker(service, worker, day, *, exclude_appointment_id=None, now=None):
    """Bookable start times (aware datetimes) for one worker on one local calendar day."""
    org = service.organization
    tz = org_tz(org)
    weekday = day.weekday()
    opening = [(h.open_time, h.close_time) for h in org.operating_hours.filter(weekday=weekday, is_closed=False)]
    schedules = list(worker.schedules.filter(weekday=weekday))
    windows = [(s.start_time, s.end_time) for s in schedules]
    breaks = [(s.break_start, s.break_end) for s in schedules if s.break_start and s.break_end]

    day_start, day_end = engine.day_bounds(day, tz)
    busy = [engine.Interval(b.start_at, b.end_at) for b in worker.blocks.filter(start_at__lt=day_end, end_at__gt=day_start)]
    booked = Appointment.objects.filter(
        worker=worker, status__in=state.BLOCKING_STATUSES, start_at__lt=day_end, end_at__gt=day_start
    )
    if exclude_appointment_id:
        booked = booked.exclude(pk=exclude_appointment_id)
    busy += [engine.Interval(a.start_at, a.end_at) for a in booked]

    return engine.generate_slots(
        day=day, tz=tz, opening_windows=opening, worker_windows=windows, break_windows=breaks, busy=busy,
        duration=timedelta(minutes=service.duration_minutes), step=timedelta(minutes=org.slot_step_minutes),
        now=now or timezone.now(), min_notice=timedelta(minutes=org.min_notice_minutes),
        max_advance=timedelta(days=org.max_advance_days),
    )


def available_slots(service, day, worker=None):
    """Slots for a service on a day. If no worker is given, slots are merged across all eligible workers."""
    if worker is not None and not eligible_workers(service).filter(pk=worker.pk).exists():
        raise DomainError("This worker does not provide that service.", code="worker_not_eligible")
    workers = [worker] if worker is not None else list(eligible_workers(service))
    by_start = {}
    for w in workers:
        for start in slots_for_worker(service, w, day):
            by_start.setdefault(start, []).append(w.id)
    duration = timedelta(minutes=service.duration_minutes)
    return [{"start": s, "end": s + duration, "worker_ids": ids} for s, ids in sorted(by_start.items())]


# ------------------------------------------------------------------ helpers
def resolve_role(appointment, user):
    """Resolve the caller's relationship to this appointment, not a permanent account role."""
    # A universal account may be a customer in one appointment and a provider elsewhere.
    if appointment.customer_id == user.id:
        return "customer"
    if user.is_superuser or user.is_staff or user.role == "admin":
        return "org_manager"
    if appointment.organization.owner_id == user.id:
        return "org_manager"
    membership = appointment.organization.members.filter(user=user).first()
    if membership and membership.role in ("owner", "manager"):
        return "org_manager"
    if appointment.worker_id and appointment.worker.user_id == user.id:
        return "worker"
    return None


def _log(appointment, from_status, to_status, actor, note=""):
    AppointmentStatusHistory.objects.create(
        appointment=appointment, from_status=from_status, to_status=to_status, changed_by=actor, note=note[:255]
    )


def _when(appointment):
    local = appointment.start_at.astimezone(org_tz(appointment.organization))
    return local.strftime("%a %d %b, %I:%M %p")


def _staff_recipients(appointment):
    users = [appointment.organization.owner]
    if appointment.worker_id and appointment.worker.user_id:
        users.append(appointment.worker.user)
    return users


def _notify_all(users, title, body, appointment, kind=Notification.Kind.BOOKING):
    seen = set()
    for user in users:
        if user and user.pk not in seen:
            seen.add(user.pk)
            notify(user, kind, title, body, {"appointment_id": appointment.pk})


def _lock_worker(worker):
    # Serialises concurrent bookings for the same worker (row lock on PostgreSQL; no-op on SQLite).
    Worker.objects.select_for_update().filter(pk=worker.pk).first()


def _pick_slot(service, candidates, start_at, *, exclude_appointment_id=None):
    """First candidate worker for whom `start_at` is a genuinely free slot, or None."""
    day = start_at.astimezone(org_tz(service.organization)).date()
    for worker in candidates:
        _lock_worker(worker)
        if start_at in slots_for_worker(service, worker, day, exclude_appointment_id=exclude_appointment_id):
            return worker
    return None


def _customer_overlap(customer, start_at, end_at, exclude_id=None):
    qs = Appointment.objects.filter(customer=customer, status__in=state.BLOCKING_STATUSES, start_at__lt=end_at, end_at__gt=start_at)
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    return qs.exists()


# ------------------------------------------------------------------ booking
@transaction.atomic
def book_appointment(*, customer, service, start_at, worker=None, notes=""):
    if not customer.is_authenticated or not customer.is_active:
        raise DomainError("An active QueueLess account is required to book.", code="forbidden", status_code=403)
    org = service.organization
    if not (org.is_published and service.is_active):
        raise DomainError("This service is not available for booking.", code="unavailable", status_code=409)

    eligible = list(eligible_workers(service))
    if worker is not None:
        if worker.pk not in {w.pk for w in eligible}:
            raise DomainError("This worker does not provide that service.", code="worker_not_eligible")
        candidates = [worker]
    else:
        candidates = eligible
    if not candidates:
        raise DomainError("No workers are available for this service.", code="no_workers", status_code=409)

    chosen = _pick_slot(service, candidates, start_at)
    if chosen is None:
        raise DomainError("That time is no longer available. Please choose another slot.", code="slot_unavailable", status_code=409)

    end_at = start_at + timedelta(minutes=service.duration_minutes)
    if _customer_overlap(customer, start_at, end_at):
        raise DomainError("You already have an appointment at this time.", code="customer_overlap", status_code=409)

    selection_fee = (
        (org.worker_selection_fee or Decimal("0.00"))
        if worker is not None
        else Decimal("0.00")
    )
    total_price = service.price + selection_fee
    status = state.CONFIRMED if org.auto_confirm else state.PENDING
    appointment = Appointment.objects.create(
        customer=customer,
        organization=org,
        service=service,
        worker=chosen,
        start_at=start_at,
        end_at=end_at,
        status=status,
        notes=notes,
        price=total_price,
        worker_selection_fee=selection_fee,
        duration_minutes=service.duration_minutes,
    )
    _log(appointment, "", status, customer, "Booked by customer")

    when = _when(appointment)
    if status == state.CONFIRMED:
        notify(customer, Notification.Kind.BOOKING, "Booking confirmed",
               f"{service.name} at {org.name}, {when}.", {"appointment_id": appointment.pk})
    else:
        notify(customer, Notification.Kind.BOOKING, "Booking received",
               f"{org.name} will confirm your {service.name} appointment for {when}.", {"appointment_id": appointment.pk})
    _notify_all(_staff_recipients(appointment), "New booking",
                f"{customer.full_name} booked {service.name} for {when}.", appointment)
    return appointment


# ------------------------------------------------------------------ status changes
@transaction.atomic
def change_status(appointment_id, action, actor, *, reason=""):
    spec = state.ACTIONS.get(action)
    if spec is None or action == "reschedule":
        raise DomainError("Unknown action.", code="unknown_action")
    target, roles = spec
    appointment = Appointment.objects.select_for_update().get(pk=appointment_id)
    role = resolve_role(appointment, actor)
    if role is None:
        raise DomainError("Appointment not found.", code="not_found", status_code=404)
    if role not in roles:
        raise DomainError("You are not allowed to do that.", code="forbidden", status_code=403)
    if not state.can_transition(appointment.status, target):
        raise DomainError(
            f"This appointment is {appointment.get_status_display().lower()} and cannot be {PAST_TENSE[action]}.",
            code="invalid_transition", status_code=409,
        )

    now = timezone.now()
    org = appointment.organization
    if action == "cancel" and role == "customer":
        if now > appointment.start_at - timedelta(hours=org.cancellation_deadline_hours):
            raise DomainError(
                f"Appointments can only be cancelled online up to {org.cancellation_deadline_hours} hour(s) before they start. "
                "Please contact the organization.", code="cancellation_window_closed", status_code=409,
            )
    if action == "no_show" and now < appointment.start_at:
        raise DomainError("An appointment can only be marked as no-show after its start time.", code="too_early", status_code=409)

    previous = appointment.status
    appointment.status = target
    if action == "check_in":
        appointment.checked_in_at = now
    elif action == "start":
        appointment.started_at = now
    elif action == "complete":
        appointment.completed_at = now
    elif action == "cancel":
        appointment.cancelled_by, appointment.cancel_reason, appointment.cancelled_at = actor, reason, now
    appointment.save()
    _log(appointment, previous, target, actor, reason or PAST_TENSE[action].capitalize())
    _notify_status_change(appointment, action, actor, role)
    return appointment


def _notify_status_change(appointment, action, actor, role):
    service, org, when = appointment.service.name, appointment.organization.name, _when(appointment)
    customer_msgs = {
        "confirm": ("Booking confirmed", f"{org} confirmed your {service} appointment for {when}."),
        "reject": ("Booking declined", f"{org} could not accept your {service} request for {when}."),
        "check_in": ("You are checked in", f"You are checked in at {org}."),
        "start": ("Your service has started", f"{service} at {org} is under way."),
        "complete": ("Service completed", f"Thanks for visiting {org}. Tell others how it went by leaving a review."),
        "no_show": ("Marked as no-show", f"You missed your {service} appointment at {org}."),
        "cancel": ("Appointment cancelled", f"Your {service} appointment at {org} for {when} was cancelled."),
    }
    if role != "customer" and action in customer_msgs:
        title, body = customer_msgs[action]
        kind = Notification.Kind.REVIEW if action == "complete" else Notification.Kind.BOOKING
        notify(appointment.customer, kind, title, body, {"appointment_id": appointment.pk})
    if role == "customer" and action == "cancel":
        _notify_all(_staff_recipients(appointment), "Appointment cancelled",
                    f"{appointment.customer.full_name} cancelled {service} for {when}.", appointment)


@transaction.atomic
def reschedule_appointment(appointment_id, actor, new_start, *, new_worker=None, reason=""):
    appointment = Appointment.objects.select_for_update().get(pk=appointment_id)
    role = resolve_role(appointment, actor)
    if role is None:
        raise DomainError("Appointment not found.", code="not_found", status_code=404)
    if role not in state.ACTIONS["reschedule"][1]:
        raise DomainError("You are not allowed to do that.", code="forbidden", status_code=403)
    if not state.can_transition(appointment.status, state.RESCHEDULED):
        raise DomainError(f"This appointment is {appointment.get_status_display().lower()} and cannot be rescheduled.",
                          code="invalid_transition", status_code=409)

    service, org = appointment.service, appointment.organization
    now = timezone.now()
    if role == "customer" and now > appointment.start_at - timedelta(hours=org.cancellation_deadline_hours):
        raise DomainError(f"Appointments can only be changed online up to {org.cancellation_deadline_hours} hour(s) before they start.",
                          code="reschedule_window_closed", status_code=409)
    if not (org.is_published and service.is_active):
        raise DomainError("This service is not available for booking.", code="unavailable", status_code=409)

    eligible = list(eligible_workers(service))
    if new_worker is not None:
        if new_worker.pk not in {w.pk for w in eligible}:
            raise DomainError("This worker does not provide that service.", code="worker_not_eligible")
        candidates = [new_worker]
    else:  # prefer the current worker, then anyone else eligible
        candidates = sorted(eligible, key=lambda w: (w.pk != appointment.worker_id, w.pk))
    chosen = _pick_slot(service, candidates, new_start, exclude_appointment_id=appointment.pk)
    if chosen is None:
        raise DomainError("That time is not available. Please choose another slot.", code="slot_unavailable", status_code=409)

    new_end = new_start + timedelta(minutes=appointment.duration_minutes)
    if _customer_overlap(appointment.customer, new_start, new_end, exclude_id=appointment.pk):
        raise DomainError("The customer already has an appointment at this time.", code="customer_overlap", status_code=409)

    previous, old_when = appointment.status, _when(appointment)
    appointment.start_at, appointment.end_at, appointment.worker = new_start, new_end, chosen
    appointment.status = state.RESCHEDULED
    appointment.save()
    _log(appointment, previous, state.RESCHEDULED, actor, reason or f"Moved from {old_when}")

    new_when = _when(appointment)
    if role == "customer":
        _notify_all(_staff_recipients(appointment), "Appointment rescheduled",
                    f"{appointment.customer.full_name} moved {service.name} from {old_when} to {new_when}.", appointment)
        notify(appointment.customer, Notification.Kind.BOOKING, "Appointment rescheduled",
               f"Your {service.name} appointment is now {new_when}.", {"appointment_id": appointment.pk})
    else:
        notify(appointment.customer, Notification.Kind.BOOKING, "Appointment rescheduled",
               f"{org.name} moved your {service.name} appointment from {old_when} to {new_when}.", {"appointment_id": appointment.pk})
    return appointment

# ------------------------------------------------------------------ chat & reminders
@transaction.atomic
def send_appointment_message(appointment_id, sender, body):
    text = (body or "").strip()
    if not text:
        raise DomainError("Message cannot be empty.", code="empty_message")

    appointment = Appointment.objects.select_related(
        "organization__owner", "worker__user", "customer", "service"
    ).get(pk=appointment_id)

    role = resolve_role(appointment, sender)
    if role is None:
        raise DomainError("Appointment not found.", code="not_found", status_code=404)

    msg = AppointmentMessage.objects.create(
        appointment=appointment,
        sender=sender,
        body=text,
    )
    preview = text if len(text) <= 120 else f"{text[:117]}..."
    payload = {"appointment_id": appointment.pk, "type": "chat"}

    if role == "customer":
        sender_name = sender.full_name or "Customer"
        _notify_all(
            _staff_recipients(appointment),
            f"New message from {sender_name}",
            f"{appointment.service.name}: {preview}",
            appointment,
            kind=Notification.Kind.MESSAGE,
        )
    else:
        notify(
            appointment.customer,
            Notification.Kind.MESSAGE,
            f"New message from {appointment.organization.name}",
            f"{appointment.service.name}: {preview}",
            payload,
        )
    return msg


def send_upcoming_reminders(minutes_ahead=60):
    now = timezone.now()
    window_end = now + timedelta(minutes=minutes_ahead)
    upcoming = list(
        Appointment.objects.select_related(
            "customer", "organization", "service", "worker__user"
        ).filter(
            status__in=[state.CONFIRMED, state.RESCHEDULED],
            reminder_sent_at__isnull=True,
            start_at__gt=now,
            start_at__lte=window_end,
        )
    )

    sent_count = 0
    for apt in upcoming:
        with transaction.atomic():
            claimed = Appointment.objects.filter(
                pk=apt.pk, reminder_sent_at__isnull=True
            ).update(reminder_sent_at=now)
            if not claimed:
                continue

            when = _when(apt)
            notify(
                apt.customer,
                Notification.Kind.REMINDER,
                "Appointment coming up soon",
                f"Reminder: {apt.service.name} at {apt.organization.name} starts at {when}.",
                {"appointment_id": apt.pk, "type": "reminder"},
            )
            if apt.worker_id and apt.worker.user_id:
                notify(
                    apt.worker.user,
                    Notification.Kind.REMINDER,
                    "Upcoming appointment",
                    f"{apt.customer.full_name or 'A client'} is booked for {apt.service.name} at {when}.",
                    {"appointment_id": apt.pk, "type": "reminder"},
                )
            sent_count += 1

    return sent_count
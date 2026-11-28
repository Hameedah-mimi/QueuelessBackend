"""Appointment lifecycle rules (Module 9): pure Python, no Django imports."""

PENDING = "pending"
CONFIRMED = "confirmed"
RESCHEDULED = "rescheduled"
CHECKED_IN = "checked_in"
IN_QUEUE = "in_queue"
IN_SERVICE = "in_service"
COMPLETED = "completed"
CANCELLED = "cancelled"
REJECTED = "rejected"
NO_SHOW = "no_show"

STATUS_CHOICES = [
    (PENDING, "Pending"), (CONFIRMED, "Confirmed"), (RESCHEDULED, "Rescheduled"), (CHECKED_IN, "Checked in"),
    (IN_QUEUE, "In queue"), (IN_SERVICE, "In service"), (COMPLETED, "Completed"), (CANCELLED, "Cancelled"),
    (REJECTED, "Rejected"), (NO_SHOW, "No-show"),
]

# Statuses that still occupy the worker's time. Cancelled / rejected / no-show free the slot up again.
BLOCKING_STATUSES = (PENDING, CONFIRMED, RESCHEDULED, CHECKED_IN, IN_QUEUE, IN_SERVICE, COMPLETED)
TERMINAL_STATUSES = (COMPLETED, CANCELLED, REJECTED, NO_SHOW)

TRANSITIONS = {
    PENDING: {CONFIRMED, REJECTED, CANCELLED, RESCHEDULED},
    CONFIRMED: {CHECKED_IN, IN_SERVICE, CANCELLED, NO_SHOW, RESCHEDULED},
    RESCHEDULED: {CONFIRMED, CHECKED_IN, IN_SERVICE, CANCELLED, NO_SHOW, RESCHEDULED},
    CHECKED_IN: {IN_QUEUE, IN_SERVICE, CANCELLED, NO_SHOW},
    IN_QUEUE: {IN_SERVICE, CANCELLED, NO_SHOW},
    IN_SERVICE: {COMPLETED},
    COMPLETED: set(),
    CANCELLED: set(),
    REJECTED: set(),
    NO_SHOW: set(),
}

# action name -> (resulting status, roles allowed to perform it)
ACTIONS = {
    "confirm": (CONFIRMED, {"org_manager"}),
    "reject": (REJECTED, {"org_manager"}),
    "check_in": (CHECKED_IN, {"org_manager", "worker"}),
    "start": (IN_SERVICE, {"org_manager", "worker"}),
    "complete": (COMPLETED, {"org_manager", "worker"}),
    "no_show": (NO_SHOW, {"org_manager", "worker"}),
    "cancel": (CANCELLED, {"customer", "org_manager"}),
    "reschedule": (RESCHEDULED, {"customer", "org_manager"}),
}


def can_transition(current: str, target: str) -> bool:
    return target in TRANSITIONS.get(current, set())


def allowed_actions(status: str, role: str) -> list[str]:
    """Actions the given role may perform right now (used by the apps to show/hide buttons)."""
    return [
        name for name, (target, roles) in ACTIONS.items()
        if role in roles and can_transition(status, target)
    ]

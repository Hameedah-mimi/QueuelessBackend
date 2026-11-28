"""Business rules for organizations that do not belong in views or serializers."""
from .models import Worker


def publish_problems(org):
    """Return a list of reasons why `org` cannot be published yet (empty list = ready)."""
    problems = []
    if not org.description.strip():
        problems.append("Add a description.")
    if not org.address.strip() or not org.city.strip():
        problems.append("Add the address and city.")
    if not org.operating_hours.filter(is_closed=False).exists():
        problems.append("Add at least one opening-hours window.")
    if not org.services.filter(is_active=True).exists():
        problems.append("Add at least one active service.")
    bookable = Worker.objects.filter(
        organization=org, is_active=True, services__is_active=True, schedules__isnull=False
    ).exists()
    if not bookable:
        problems.append("Add at least one active worker with a weekly schedule and an assigned service.")
    return problems

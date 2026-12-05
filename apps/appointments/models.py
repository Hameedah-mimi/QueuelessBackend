from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from apps.core.models import TimeStampedModel
from apps.organizations.models import Organization, Service, Worker

from . import state


class Appointment(TimeStampedModel):
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="appointments")
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="appointments")
    service = models.ForeignKey(Service, on_delete=models.PROTECT, related_name="appointments")
    worker = models.ForeignKey(Worker, null=True, blank=True, on_delete=models.SET_NULL, related_name="appointments")

    start_at = models.DateTimeField(db_index=True)
    end_at = models.DateTimeField()
    status = models.CharField(max_length=12, choices=state.STATUS_CHOICES, default=state.PENDING, db_index=True)
    notes = models.TextField(blank=True, help_text="Note from the customer.")

    # snapshots: later price/duration edits must not change history
    price = models.DecimalField(max_digits=10, decimal_places=2)
    worker_selection_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    duration_minutes = models.PositiveIntegerField()

    cancelled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    cancel_reason = models.TextField(blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    reminder_sent_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-start_at"]
        indexes = [
            models.Index(fields=["organization", "start_at"]),
            models.Index(fields=["worker", "start_at"]),
            models.Index(fields=["customer", "status"]),
        ]
        constraints = [models.CheckConstraint(condition=Q(end_at__gt=F("start_at")), name="appointment_end_after_start")]

    def __str__(self):
        return f"#{self.pk} {self.service} {self.start_at:%Y-%m-%d %H:%M} [{self.status}]"


class AppointmentStatusHistory(models.Model):
    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name="history")
    from_status = models.CharField(max_length=12, blank=True)
    to_status = models.CharField(max_length=12)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name_plural = "appointment status history"


class AppointmentMessage(models.Model):
    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_appointment_messages")
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"Msg #{self.pk} on Appt #{self.appointment_id}"
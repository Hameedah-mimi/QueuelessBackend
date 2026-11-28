# Architecture notes

## Data model (Module 13)
```
User ──< Organization ──< Service
 │            │  └──< Worker ──< WorkerSchedule
 │            │         ├──< AvailabilityBlock
 │            │         └──< WorkerService >── Service        (many-to-many)
 │            ├──< OperatingHour
 │            ├──< OrganizationImage
 │            └── Category
 ├──< Appointment >── Organization, Service, Worker?   (+ AppointmentStatusHistory)
 ├──< Favourite >── Organization
 ├──< Notification
 └──< AuditLog (as actor)
```
Planned next: Queue, QueueEntry, Review, Report, SearchEvent (see NEXT_STEPS.md).

## How a booking is validated (Modules 17 & 24)
1. Customer account, published organization, active service.
2. Worker must be active and assigned to the service (or one is auto-picked).
3. **Slot check**: the requested start must be in the engine's slot list for that worker and day:
   opening hours ∩ worker shift − break − leave − existing active appointments, on the step grid,
   respecting minimum notice and maximum advance window.
4. The worker row is locked (`SELECT ... FOR UPDATE`) before the check, so two simultaneous requests for the same
   worker are processed one after the other; the second sees the first booking and fails with 409.
5. The customer cannot hold two overlapping active appointments.
6. Appointment is created (price and duration snapshotted), history row written, notifications sent.

## Status lifecycle (Module 9)
```
pending ─► confirmed ─► checked_in ─► in_queue ─► in_service ─► completed
   │          │  ▲          │                       
   │          ▼  │          └─► (no_show / cancelled)
   │     rescheduled        
   └─► rejected / cancelled
```
Terminal: completed, cancelled, rejected, no_show (they free the slot, except completed). Rules are in
`appointments/state.py`; who may trigger each action (customer / manager / worker) is in the same file.

## Security checklist mapped to Module 15
| Requirement | Where |
|---|---|
| Password hashing, validators (min length 10, common/numeric/similarity checks) | Django auth + `AUTH_PASSWORD_VALIDATORS` |
| Firebase ID-token verification; Django synchronizes the Firebase UID and profile into its own user table | `core/firebase_authentication.py`, `accounts` app |
| Universal customer accounts; organization ownership/membership and worker assignments govern provider permissions | `core/permissions.py`, organization memberships |
| Record-level isolation (users only reach permitted records) | scoped `get_queryset` in every viewset |
| Server-side validation, no mass-assignment of role / verification / rating fields | serializers (`read_only_fields`) |
| Firebase manages password reset and email verification; Django sends booking and messaging notification emails through SMTP | Firebase Auth, `notifications/services.py` |
| Rate limiting on auth and booking writes | `throttle_scope` ("auth", "booking") |
| Race-condition safe booking | row lock + optional DB exclusion constraint |
| Audit trail | `core.AuditLog`, written for organization and auth events; append-only in admin |
| HTTPS, HSTS, secure cookies when DEBUG is off | `settings.py` |
Still to do: upload validation (when file upload is added), dependency/vulnerability scanning, penetration testing pass.

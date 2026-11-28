# QueueLess backend

Django + Django REST Framework + PostgreSQL API for the QueueLess appointment and queue platform
(see the Tech Master project documentation). This first milestone is the **vertical slice** from the
document's checklist: a customer picks an organization, a service and an eligible worker, sees real
availability, books a time, and the organization manages that booking from its dashboard.

## What is built

| Area | Status |
|---|---|
| Accounts: Firebase ID-token authentication, Django profile synchronization, universal accounts | updated |
| Organizations: profile, categories, opening hours, images, favourites, publish/verify flow | built |
| Services, workers, worker-service assignment, weekly schedules (with breaks), leave/blocked time | built |
| Public discovery: search, filter by category/city/rating/price/service, detail with services & workers | built |
| Availability engine (opening hours ∩ worker shift − breaks − leave − existing bookings, min notice, max advance) | built |
| Booking with double-booking protection, auto-assign worker, confirm/reject, check-in, start, complete, no-show, cancel (deadline rules), reschedule, status history | built |
| In-app notifications and configurable email delivery for booking events | built (push/FCM hook remains a stub) |
| Organization dashboard numbers | built |
| Audit log + Django admin moderation (verify / reject / unpublish organizations) | built |
| Digital queue, reviews & ratings, reports, analytics endpoints, admin API | **next** (see `docs/NEXT_STEPS.md`) |

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                      # only if .env does not already exist; otherwise merge the settings

# Option A - PostgreSQL (recommended; matches production)
docker compose up -d db
# Option B - no Docker: set DJANGO_DB=sqlite in .env

python manage.py migrate
python manage.py createsuperuser          # becomes a platform admin
python manage.py seed_demo                # optional: Glow Beauty Salon + demo users from the Figma screens
python manage.py runserver
```

* API base URL: `http://localhost:8000/api/v1/`
* Interactive docs: `http://localhost:8000/api/docs/` (OpenAPI schema at `/api/schema/`)
* Admin site: `http://localhost:8000/admin/`

> The Firebase UID migration is included. Run `migrate` after configuring your local environment.

## Run the tests

```bash
python manage.py test                                      # everything
python -m unittest apps.appointments.tests.test_engine     # scheduling engine only (no Django needed)
```

## Try the booking flow (after `seed_demo`)

```bash
# 1. Sign in with Firebase in the frontend and obtain the Firebase ID token.
# 2. Synchronize the Firebase identity with Django:
curl -s -X POST localhost:8000/api/v1/auth/firebase/ -H "Authorization: Bearer <FIREBASE_ID_TOKEN>"
# 3. find the service id:  GET /api/v1/organizations/   then   GET /api/v1/organizations/<id>/
# 4. see open slots:       GET /api/v1/services/<service_id>/availability/?date=2026-12-07
# 5. book one:
curl -s -X POST localhost:8000/api/v1/appointments/ -H "Authorization: Bearer <FIREBASE_ID_TOKEN>" \
  -H 'Content-Type: application/json' \
  -d '{"service": <service_id>, "start_at": "2026-12-07T10:00:00+01:00", "notes": "Shoulder-length please"}'
```
Use a Firebase-authenticated account that owns an organization to open `GET /api/v1/manage/dashboard/`. Demo users created by `seed_demo` must also exist in Firebase before they can authenticate through the API.

## Project layout

```
config/                 settings, root urls
apps/core/              base model, audit log, permissions, error format, test helpers
apps/accounts/          custom User profile, Firebase ID-token auth and profile synchronization
apps/organizations/     orgs, services, workers, schedules, hours, public + manager APIs
apps/appointments/      availability engine, state machine, booking service, API, dashboard
apps/notifications/     in-app notifications (+ push hook)
docs/                   API reference, architecture notes, next steps, PostgreSQL hardening SQL
```

## Important design decisions

* **Business rules live in services, not views.** `appointments/services.py` is the only place that creates or
  changes appointments; views just validate input and call it.
* **The availability engine is pure Python** (`appointments/engine.py`, `state.py`): no database, fully unit tested.
* **Double booking** is prevented by locking the worker row inside a transaction, then re-checking the slot.
  `docs/postgres_hardening.sql` adds a database-level exclusion constraint as a second line of defence.
* **Time zones**: datetimes are stored in UTC; opening hours and schedules are interpreted in the organization's
  own `timezone` (default `Africa/Lagos`).
* **Permissions** are enforced in the API on every request: querysets are scoped to the caller, so other
  people's records return 404, not 403. Workers never receive customer phone/email.
* **Errors** always look like `{"error": {"code", "message", "details"}}`.

## Honest status of verification

Written and checked in an environment without Django installed. What was actually executed:

* the scheduling engine and state machine: **27 unit tests pass**
* every Python file **compiles**, and a static check confirms **all imports and names resolve**

What has **not** been executed yet: the Django layer (models, migrations, API, the 61 Django tests).
Run `python manage.py test` first; if anything fails, send me the output and I will fix it.


See [Firebase and email setup](docs/FIREBASE_AND_EMAIL_SETUP.md) for the required local configuration and frontend request flow.

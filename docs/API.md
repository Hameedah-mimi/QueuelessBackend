# QueueLess API reference (v1)

Base URL `/api/v1/`. JSON in, JSON out. Authenticate with `Authorization: Bearer <Firebase ID token>`.
Lists are paginated: `{"count", "next", "previous", "results"}` (`?page=`, `?page_size=`).
Errors: `{"error": {"code": "slot_unavailable", "message": "...", "details": null}}`.

All active users are universal accounts and may book appointments. Organization owners/managers and assigned workers receive organization permissions from their membership and worker records. "Public" = no login needed.

## Auth (`/auth/`)
| Method & path | Who | Purpose |
|---|---|---|
| POST `firebase/` | Firebase-authenticated | Verify Firebase ID token and create/update the Django user profile |
| GET/PATCH `me/` | any authenticated user | Read/update own Django profile; email and internal legacy role are read-only |
| DELETE `me/delete-account/` | any authenticated user | Delete local QueueLess profile; Firebase account deletion is handled by the client |
| GET `users/` | platform admin | Admin user directory |

Firebase handles signup, login, email verification and password reset. The backend no longer accepts Django email/password registration or login.

## Discovery (customer app)
| Method & path | Who | Purpose |
|---|---|---|
| GET `categories/` | public | category chips |
| GET `organizations/` | public | filters: `search`, `category` (slug), `city`, `min_rating`, `min_price`, `max_price`, `service`, `verified`, `accepts_walk_ins`; `ordering` = `-rating_avg`, `name`, `starting_price` |
| GET `organizations/{id}/` | public | profile with images, opening hours, active services, active workers |
| POST/DELETE `organizations/{id}/favourite/` | authenticated user | add/remove favourite |
| GET `organizations/favourites/` | authenticated user | my favourites |
| GET `services/` , `services/{id}/` | public | `?organization=` filter |
| GET `services/{id}/workers/` | public | eligible workers for the service |
| GET `services/{id}/availability/?date=YYYY-MM-DD[&worker=ID]` | public | `{timezone, duration_minutes, slots:[{start, end, worker_ids}]}` |

## Booking
| Method & path | Who | Purpose |
|---|---|---|
| POST `appointments/` | authenticated user | `{service, worker?, start_at, notes?}` -> 201 appointment. 409 `slot_unavailable` if taken |
| GET `appointments/` | C / M / W / A | scoped to the caller. Filters: `status=pending,confirmed`, `date`, `date_from`, `date_to`, `upcoming`, `organization`, `worker`, `service`; `search` |
| GET `appointments/{id}/` | related users | includes `allowed_actions` and `cancel_deadline` |
| GET `appointments/{id}/history/` | related users | status history |
| POST `appointments/{id}/cancel/` | customer (before deadline), organization manager | `{reason?}` |
| POST `appointments/{id}/reschedule/` | customer (before deadline), organization manager | `{start_at, worker?, reason?}` |
| POST `appointments/{id}/confirm/` `reject/` | M | for organizations that approve manually |
| POST `appointments/{id}/check-in/` `start/` `complete/` | M, W | |
| POST `appointments/{id}/no-show/` | M, W | only after the start time |

Statuses: `pending, confirmed, rescheduled, checked_in, in_queue, in_service, completed, cancelled, rejected, no_show`.

## Messaging
| Method & path | Who | Purpose |
|---|---|---|
| GET `chat/conversations/` | conversation participant | List the caller's conversations |
| POST `chat/conversations/start/` | authenticated user | `{organization_id}` start/retrieve a conversation |
| GET `chat/conversations/{id}/messages/` | participant | Read messages and mark incoming messages read |
| POST `chat/conversations/{id}/send/` | participant | `{text}` send a message; other participants receive an in-app/email notification when email is configured |

## Notifications
`GET notifications/` · `GET notifications/unread-count/` · `POST notifications/{id}/read/` · `POST notifications/read-all/`

## Organization management (owners/managers; scoped to organizations where the caller is owner or manager)
| Path | Notes |
|---|---|
| `manage/organizations/` CRUD | plus POST `{id}/publish/` (400 `not_ready` lists what is missing), `{id}/unpublish/`, `{id}/submit-verification/` |
| `manage/services/` CRUD | `?organization=`, `?is_active=` |
| `manage/workers/` CRUD | `service_ids: [..]` assigns services; `user_email` links an existing universal QueueLess account |
| `manage/schedules/` CRUD | weekly working window, optional break; weekday 0 = Monday |
| `manage/blocks/` CRUD | one-off unavailable periods (leave) |
| `manage/operating-hours/` CRUD | opening windows per weekday |
| `manage/images/` CRUD | gallery images (URLs) |
| GET `manage/dashboard/[?organization=ID]` | today's numbers, pending requests, 7-day outlook, 30-day no-show rate, today's appointments |

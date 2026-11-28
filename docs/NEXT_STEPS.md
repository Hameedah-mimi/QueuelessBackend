# Next steps (in order)

1. **Run and fix**: `makemigrations`, `migrate`, `python manage.py test`. Commit the migrations.
2. **Apply `docs/postgres_hardening.sql`** on PostgreSQL (booking exclusion constraint). Test a conflicting insert.
3. **Digital queue (Module 9)**: `Queue` per organization/day, `QueueEntry` (number, status, position),
   endpoints: join, status, call next, mark served, leave. Real-time updates via Django Channels (WebSocket) or polling first.
4. **Reviews & reports (Module 14)**: review only after a completed appointment, one per appointment,
   update `Organization.rating_avg/rating_count`; `Report` + admin moderation endpoints.
5. **Platform admin API (Module 8)**: organization verification queue, user suspension, category management,
   review moderation (the Django admin already covers a basic version).
6. **Analytics (Module 16)**: bookings over time, popular services, busiest hours, worker activity, cancellation / no-show rates.
7. **Notifications**: reminders before appointments (Celery beat or a scheduled command), FCM push with stored device tokens.
8. **Media uploads**: signed uploads to cloud storage (S3 / Cloudinary), file type and size validation.
9. **Worker invites**: email invitation link instead of linking an existing account.
10. **Production**: Docker image, gunicorn, HTTPS, backups, logging/monitoring, secrets outside the repo.

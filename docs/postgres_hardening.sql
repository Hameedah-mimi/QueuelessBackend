-- Run once on PostgreSQL after `migrate`. Second line of defence against double booking:
-- the database itself refuses two active appointments for the same worker whose time ranges overlap.
-- (The application already prevents this with a row lock + slot re-check; this catches any bug or manual insert.)

CREATE EXTENSION IF NOT EXISTS btree_gist;

ALTER TABLE appointments_appointment
    ADD CONSTRAINT appointment_no_worker_overlap
    EXCLUDE USING gist (
        worker_id WITH =,
        tstzrange(start_at, end_at) WITH &&
    )
    WHERE (
        worker_id IS NOT NULL
        AND status IN ('pending', 'confirmed', 'rescheduled', 'checked_in', 'in_queue', 'in_service', 'completed')
    );

-- To remove:  ALTER TABLE appointments_appointment DROP CONSTRAINT appointment_no_worker_overlap;

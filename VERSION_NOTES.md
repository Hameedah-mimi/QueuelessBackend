# QueueLess backend update notes

This ZIP is based on the backend source supplied for the November 13, 2026 update.

- Firebase Admin SDK ID-token authentication is enabled.
- First authenticated Firebase request creates or links the Django user profile and stores `firebase_uid`.
- Django remains the source of application data: profile fields, organizations, memberships, services, workers, appointments, notifications and chat.
- Registration and login no longer use Django password/JWT endpoints. Firebase handles signup, login, verification and password reset.
- All active users may book appointments; organization owner/manager access is based on ownership/membership.
- The organization owner receives a primary Worker profile. Newly created services are assigned to that profile for solo-provider booking.
- Existing universal users can be linked to worker profiles by email; their account does not need a permanent worker role.
- In-app notification events can also send SMTP email. Chat messages create in-app/email notifications for the other participant(s).
- Chat URL import, avatar serialization and message-sending participant authorization were corrected.
- Added the `firebase_uid` database migration and `.env.example` configuration for Firebase and SMTP.
- The archive intentionally excludes `.env`, `.venv`, local databases, Python cache files and Firebase private keys.

Verification performed here: Python compilation succeeded; 27 appointment-engine tests and 13 scheduling-pure tests passed. The full Django API test suite was not run because Django and its dependencies are not installed in this execution environment.

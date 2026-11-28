# QueueLess Firebase Authentication and Email Setup

## Authentication design

- Firebase Authentication handles signup, login, email verification and password reset.
- React sends the Firebase ID token in `Authorization: Bearer <ID_TOKEN>` on API requests.
- Django verifies the token with Firebase Admin SDK.
- Django creates or updates a local `accounts.User` record, including the Firebase UID, email, display name, phone number and photo URL.
- Organizations, memberships, services, appointments, notifications and messages remain in the Django database.
- Every active account can book appointments. Organization permissions come from organization ownership/membership, not a signup role selector. The legacy `role` column remains for existing records and platform-admin compatibility; do not use it to decide whether a person can book.

## 1. Install backend packages

```bash
pip install -r requirements.txt
```

## 2. Configure Firebase Admin

1. In Firebase Console, open Project settings → Service accounts.
2. Generate a private key if you have not already done so.
3. Store the JSON file outside the project repository, for example `C:/secure/queueless-firebase-admin.json`.
4. Add `FIREBASE_PROJECT_ID` and `FIREBASE_SERVICE_ACCOUNT_PATH` to your local `.env`. Keep your existing database settings; do not overwrite a working `.env` with the example file.
5. Never commit or share the private key JSON. If it was exposed, revoke it in Google Cloud IAM and generate a replacement.

The server can also use Google Application Default Credentials on supported cloud hosts when no key-file path is configured.

## 3. Apply database migration

```bash
python manage.py migrate
```

This adds the unique, nullable `firebase_uid` field to the existing Django User table. Existing users can be linked to Firebase by matching email on their first successful Firebase-authenticated request.

## 4. Frontend request flow

After Firebase signup or login, get the current ID token and send it to Django:

```javascript
const idToken = await auth.currentUser.getIdToken();
const response = await fetch(`${API_URL}/auth/firebase/`, {
  method: "POST",
  headers: { Authorization: `Bearer ${idToken}` },
});
const data = await response.json();
```

For all subsequent API requests, use the same `Authorization` header. Refresh the token with Firebase (`getIdToken()`); do not use Django JWT refresh endpoints.

Useful endpoints:

- `POST /api/v1/auth/firebase/` — verify token and synchronize/return the Django profile.
- `GET /api/v1/auth/me/` — get the current Django profile.
- `PATCH /api/v1/auth/me/` — update editable profile fields such as name, phone and avatar URL.
- `DELETE /api/v1/auth/me/delete-account/` — delete the local QueueLess profile. The endpoint also deletes the linked Firebase identity through Firebase Admin before deleting the Django profile.

## 5. Configure email notifications

The backend queues an email after an in-app notification is committed. Appointment booking, confirmation, cancellation, rescheduling and other notification events use this service. Email failures are logged and do not roll back bookings.

For Gmail, enable 2-Step Verification and create a Google App Password. Put that App Password in `EMAIL_HOST_PASSWORD`; do not use your normal Gmail password. Configure `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `FRONTEND_URL` and `EMAIL_NOTIFICATIONS_ENABLED` in `.env`.

Use `EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend` while developing if you want to inspect emails in the terminal without sending them. Set `EMAIL_NOTIFICATIONS_ENABLED=false` to disable notification emails.

## 6. Solo provider booking

When an organization is created, its owner receives a primary Worker profile and owner membership. When the owner creates a service through `manage/services/`, that service is automatically assigned to the owner's primary Worker profile. The owner must still configure operating hours and the primary worker's weekly schedule before the availability endpoint can return bookable slots. Additional staff can be added later.

## Important

This backend package does not contain your Firebase private key or email password. Add those values only to your local `.env`, which is ignored by Git.

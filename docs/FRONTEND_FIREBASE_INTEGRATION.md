# React frontend changes required for Firebase-first QueueLess

The backend now expects Firebase ID tokens, not Django JWT access tokens.

## After Firebase signup or login

```javascript
const credential = await createUserWithEmailAndPassword(auth, email, password);
await updateProfile(credential.user, { displayName: fullName });

const idToken = await credential.user.getIdToken();
const response = await fetch(`${API_URL}/auth/firebase/`, {
  method: "POST",
  headers: { Authorization: `Bearer ${idToken}` },
});
const { user } = await response.json();
```

Use Firebase's `signInWithEmailAndPassword` for login. For signup, collect name/email/password only; do not ask the user to choose customer, worker or organization manager.

## Attach the token to API requests

```javascript
const currentUser = auth.currentUser;
const idToken = currentUser ? await currentUser.getIdToken() : null;

const response = await fetch(`${API_URL}/organizations/`, {
  headers: idToken ? { Authorization: `Bearer ${idToken}` } : {},
});
```

A shared Axios request interceptor can do this once for the whole app. Call `getIdToken()` so Firebase refreshes an expired token when necessary.

## Profile and organization navigation

- `GET /auth/me/` returns the Django profile for the signed-in Firebase user.
- `PATCH /auth/me/` updates editable profile fields (full name, phone, avatar URL).
- Every authenticated user may create an organization through `POST /manage/organizations/`.
- The organization creator is automatically the owner and gets a primary Worker profile.
- Add services through `POST /manage/services/`; if no organization ID is supplied, the first managed organization is used. The owner's primary Worker profile is automatically assigned to each new service.
- The owner must configure opening hours and a weekly worker schedule before the service has available slots.
- To add a team member, the person must first have a QueueLess account. The organization owner/manager can create a Worker profile and supply `user_email` to link that account.

## Important compatibility note

The backend no longer exposes `/auth/register/`, `/auth/login/`, `/auth/refresh/` or Django password-reset endpoints. Update the React authentication context and API client to use Firebase. The legacy `role` property may still appear in profile JSON for older screens, but it is not the source of customer/provider permissions. Use organization ownership and memberships to decide whether to show organization controls.

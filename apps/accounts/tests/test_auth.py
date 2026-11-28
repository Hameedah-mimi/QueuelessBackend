from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.core.testing import make_user


class AuthTests(APITestCase):
    def test_password_register_and_login_endpoints_are_removed(self):
        self.assertEqual(self.client.post("/api/v1/auth/register/", {}, format="json").status_code, 404)
        self.assertEqual(self.client.post("/api/v1/auth/login/", {}, format="json").status_code, 404)

    def test_me_requires_firebase_authentication(self):
        self.assertEqual(self.client.get("/api/v1/auth/me/").status_code, 401)

    def test_profile_cannot_change_internal_role(self):
        user = make_user("bola@example.com")
        self.client.force_authenticate(user)
        response = self.client.patch("/api/v1/auth/me/", {"role": "admin", "full_name": "Bola A"}, format="json")
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.role, "customer")
        self.assertEqual(user.full_name, "Bola A")

    def test_firebase_uid_is_unique_and_saved_in_django(self):
        user = make_user("ada@example.com", firebase_uid="firebase-uid-ada")
        self.assertEqual(User.objects.get(firebase_uid="firebase-uid-ada"), user)

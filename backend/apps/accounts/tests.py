import re

from django.core import mail
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIRequestFactory, APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .models import AccountToken, User
from .views import LoginThrottle, SensitiveThrottle


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=True,
    APP_ENCRYPTION_KEYS=["AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="],
    REST_FRAMEWORK={
        "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
        "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
        "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
        "DEFAULT_THROTTLE_RATES": {"login": "1000/minute", "sensitive": "1000/hour"},
    },
)
class AccountsAPITests(APITestCase):
    password = "Unique-Secure-Account-Password-739!"

    def setUp(self):
        super().setUp()
        LoginThrottle.THROTTLE_RATES = {**LoginThrottle.THROTTLE_RATES, "login": "1000/minute"}
        SensitiveThrottle.THROTTLE_RATES = {**SensitiveThrottle.THROTTLE_RATES, "sensitive": "1000/hour"}

    def post(self, url, data, **kwargs):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(url, data, **kwargs)

    def user(self, email="verified@example.com", password=None, active=True):
        return User.objects.create_user(email=email, password=password or self.password, is_active=active)

    def register(self, email="new@example.com", password=None, confirm=None):
        password = password or self.password
        return self.post(reverse("register"), {
            "email": email, "password": password, "password_confirm": confirm or password,
        }, format="json")

    def token_from_email(self, message=0):
        return re.search(r"token in the PlusOps API: (\S+)", mail.outbox[message].body).group(1)

    def verify(self, email, token):
        return self.post(reverse("verify-email"), {"email": email, "token": token}, format="json")

    def login(self, email="verified@example.com", password=None):
        return self.post(reverse("login"), {"email": email, "password": password or self.password}, format="json")

    def test_registration_creates_inactive_user_and_emails_hashed_token(self):
        response = self.register("New@Example.com")
        user = User.objects.get(email="new@example.com")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertFalse(user.is_active)
        self.assertTrue(user.check_password(self.password))
        self.assertEqual(len(mail.outbox), 1)
        self.assertNotIn(self.token_from_email(), AccountToken.objects.get(user=user).token_hash)

    def test_duplicate_email_case_insensitive(self):
        self.user(email="existing@example.com")
        self.assertEqual(self.register("Existing@Example.com").status_code, status.HTTP_400_BAD_REQUEST)

    def test_invalid_email_mismatch_short_and_weak_passwords(self):
        self.assertEqual(self.register("bad-email").status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.register("mismatch@example.com", confirm="Different-Password-829!/").status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.register("short@example.com", password="123").status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.register("weak@example.com", password="password").status_code, status.HTTP_400_BAD_REQUEST)

    def test_email_verification_is_single_use_and_login_requires_verification(self):
        self.register()
        token = self.token_from_email()
        self.assertEqual(self.login("new@example.com").status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.verify("new@example.com", token).status_code, status.HTTP_200_OK)
        self.assertEqual(self.verify("new@example.com", token).status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("access", self.login("new@example.com").data)

    def test_invalid_and_expired_verification_tokens(self):
        self.register()
        token = AccountToken.objects.get(user__email="new@example.com")
        token.expires_at = token.created_at
        token.save(update_fields=("expires_at",))
        self.assertEqual(self.verify("new@example.com", "invalid").status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.verify("new@example.com", self.token_from_email()).status_code, status.HTTP_400_BAD_REQUEST)

    def test_resend_invalidates_previous_and_hides_account_existence(self):
        self.register()
        old_token = self.token_from_email()
        response = self.post(reverse("resend-verification"), {"email": "new@example.com"}, format="json")
        new_token = self.token_from_email(1)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotEqual(old_token, new_token)
        self.assertEqual(self.verify("new@example.com", old_token).status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.verify("new@example.com", new_token).status_code, status.HTTP_200_OK)
        generic = self.post(reverse("resend-verification"), {"email": "missing@example.com"}, format="json")
        self.assertEqual(response.data, generic.data)

    def test_login_errors_are_generic_and_reject_bad_password(self):
        self.user()
        self.assertEqual(self.login(password="wrong-password").status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.login("missing@example.com").data, self.login("verified@example.com", "wrong-password").data)

    def test_protected_profile_requires_auth_and_only_exposes_safe_fields(self):
        url = reverse("me")
        self.assertEqual(self.client.get(url).status_code, status.HTTP_401_UNAUTHORIZED)
        user = self.user()
        self.client.force_authenticate(user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(set(response.data), {"id", "email", "first_name", "last_name", "date_joined"})
        self.assertNotIn("password", response.data)

    def test_profile_patch_only_changes_permitted_fields(self):
        user = self.user()
        self.client.force_authenticate(user)
        response = self.client.patch(reverse("me"), {"first_name": "Farid", "is_staff": True, "email": "other@example.com"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        user.refresh_from_db()
        self.assertEqual(user.first_name, "Farid")
        self.assertFalse(user.is_staff)
        self.assertEqual(user.email, "verified@example.com")

    def test_jwt_refresh_rotates_and_blacklists_previous_refresh(self):
        self.user()
        pair = self.login().data
        response = self.post(reverse("token-refresh"), {"refresh": pair["refresh"]}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotEqual(pair["refresh"], response.data["refresh"])
        old_again = self.post(reverse("token-refresh"), {"refresh": pair["refresh"]}, format="json")
        self.assertEqual(old_again.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_blacklists_refresh_token(self):
        user = self.user()
        refresh = str(RefreshToken.for_user(user))
        self.client.force_authenticate(user)
        self.assertEqual(self.post(reverse("logout"), {"refresh": refresh}, format="json").status_code, status.HTTP_204_NO_CONTENT)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.post(reverse("token-refresh"), {"refresh": refresh}, format="json").status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_cannot_revoke_another_users_refresh_token(self):
        user = self.user()
        other = self.user(email="other@example.com")
        refresh = str(RefreshToken.for_user(other))
        self.client.force_authenticate(user)
        response = self.post(reverse("logout"), {"refresh": refresh}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.post(reverse("token-refresh"), {"refresh": refresh}, format="json").status_code, status.HTTP_200_OK)

    def test_change_password_requires_current_password_and_updates_credential(self):
        user = self.user()
        self.client.force_authenticate(user)
        url = reverse("change-password")
        bad = self.post(url, {"current_password": "bad", "new_password": "Another-Secure-Password-829!"}, format="json")
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)
        new_password = "Another-Secure-Password-829!"
        response = self.post(url, {"current_password": self.password, "new_password": new_password}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        user.refresh_from_db()
        self.assertTrue(user.check_password(new_password))

    def test_password_reset_is_generic_single_use_and_rejects_expired(self):
        user = self.user()
        original_refresh = self.login().data["refresh"]
        request_url = reverse("password-reset-request")
        generic = self.post(request_url, {"email": "missing@example.com"}, format="json")
        existing = self.post(request_url, {"email": user.email}, format="json")
        self.assertEqual(existing.data, generic.data)
        token = self.token_from_email()
        new_password = "Reset-Secure-Password-482!"
        payload = {"email": user.email, "token": token, "new_password": new_password}
        self.assertEqual(self.post(reverse("password-reset-confirm"), payload, format="json").status_code, status.HTTP_200_OK)
        user.refresh_from_db()
        self.assertTrue(user.check_password(new_password))
        self.assertEqual(self.post(reverse("password-reset-confirm"), payload, format="json").status_code, status.HTTP_400_BAD_REQUEST)
        revoked = self.post(reverse("token-refresh"), {"refresh": original_refresh}, format="json")
        self.assertEqual(revoked.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_password_reset_rejects_invalid_token(self):
        user = self.user()
        response = self.post(reverse("password-reset-confirm"), {
            "email": user.email,
            "token": "invalid",
            "new_password": "Reset-Secure-Password-482!",
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_password_reset_expired_token_is_rejected(self):
        user = self.user()
        self.post(reverse("password-reset-request"), {"email": user.email}, format="json")
        token = self.token_from_email()
        account_token = AccountToken.objects.get(user=user)
        account_token.expires_at = account_token.created_at
        account_token.save(update_fields=("expires_at",))
        response = self.post(reverse("password-reset-confirm"), {
            "email": user.email, "token": token, "new_password": "Reset-Secure-Password-482!",
        }, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class ThrottleClientIdentTests(SimpleTestCase):
    """Rate limits must key on the client IP that the trusted proxy saw."""

    def ident(self, num_proxies, remote_addr="172.21.0.5", forwarded_for=None):
        meta = {"REMOTE_ADDR": remote_addr}
        if forwarded_for is not None:
            meta["HTTP_X_FORWARDED_FOR"] = forwarded_for
        request = APIRequestFactory().post("/api/accounts/login/", **meta)
        with override_settings(REST_FRAMEWORK={"NUM_PROXIES": num_proxies}):
            return LoginThrottle().get_ident(request)

    def test_client_ip_added_by_nginx_is_used(self):
        self.assertEqual(self.ident(1, forwarded_for="203.0.113.7"), "203.0.113.7")

    def test_client_supplied_forwarded_for_cannot_spoof_the_ident(self):
        # Nginx appends the real peer address to whatever the client sent.
        self.assertEqual(self.ident(1, forwarded_for="198.51.100.1, 203.0.113.7"), "203.0.113.7")

    def test_load_balancer_in_front_of_nginx(self):
        self.assertEqual(
            self.ident(2, forwarded_for="198.51.100.1, 203.0.113.7, 10.0.0.2"), "203.0.113.7"
        )

    def test_direct_request_without_proxy_header_uses_peer_address(self):
        self.assertEqual(self.ident(1, remote_addr="203.0.113.9"), "203.0.113.9")

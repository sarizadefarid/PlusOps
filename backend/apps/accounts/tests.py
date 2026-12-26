import re

from django.core.cache import cache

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
        "DEFAULT_THROTTLE_RATES": {
            "login": "1000/minute",
            "sensitive": "1000/hour",
            "login_email": "1000/hour",
            "sensitive_email": "1000/hour",
            "token_refresh": "1000/minute",
            "password_change": "1000/hour",
        },
    },
)
class AccountsAPITests(APITestCase):
    password = "Unique-Secure-Account-Password-739!"

    def setUp(self):
        super().setUp()
        cache.clear()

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

    def test_duplicate_email_is_indistinguishable_from_new_registration(self):
        # SEC-05: the response must not reveal that the address is taken.
        self.user(email="existing@example.com")
        duplicate = self.register("Existing@Example.com")
        fresh = self.register("fresh@example.com")
        self.assertEqual(duplicate.status_code, status.HTTP_201_CREATED)
        self.assertEqual(duplicate.data["message"], fresh.data["message"])
        self.assertEqual(set(duplicate.data["user"]), {"email"})
        self.assertEqual(User.objects.filter(email="existing@example.com").count(), 1)
        self.assertTrue(User.objects.get(email="existing@example.com").check_password(self.password))

    def test_registering_unverified_address_again_resends_verification(self):
        self.register("pending@example.com")
        response = self.register("pending@example.com")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(self.verify("pending@example.com", self.token_from_email(1)).status_code, status.HTTP_200_OK)

    def test_concurrent_duplicate_registration_is_not_a_500(self):
        # BUG-07: the existence check passes for both racers; the loser hits
        # the unique constraint and must get the normal response.
        from unittest import mock

        self.user(email="race@example.com", active=False)
        with mock.patch("apps.accounts.services.User.objects.filter") as flt:
            flt.return_value.exists.return_value = False
            flt.return_value.first.return_value = None
            response = self.register("race@example.com")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(User.objects.filter(email="race@example.com").count(), 1)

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


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    CELERY_TASK_ALWAYS_EAGER=True,
    APP_ENCRYPTION_KEYS=["AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="],
)
class AnonymousThrottleBypassTests(APITestCase):
    """SEC-02: a valid Bearer token must not switch the account throttles off."""

    password = "Unique-Secure-Account-Password-739!"

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email="victim@example.com", password=self.password, is_active=True
        )
        self.attacker = User.objects.create_user(
            email="attacker@example.com", password=self.password, is_active=True
        )
        access = RefreshToken.for_user(self.attacker).access_token
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    def tearDown(self):
        cache.clear()

    def set_rates(self, **rates):
        merged = {
            "login": "1000/minute",
            "login_email": "1000/hour",
            "sensitive": "1000/hour",
            "sensitive_email": "1000/hour",
            **rates,
        }
        override = override_settings(REST_FRAMEWORK={
            "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
            "DEFAULT_THROTTLE_RATES": merged,
        })
        override.enable()
        self.addCleanup(override.disable)

    def test_authenticated_login_attempts_are_still_throttled_per_ip(self):
        self.set_rates(login="3/minute", login_email="1000/hour")
        codes = [
            self.client.post(reverse("login"), {"email": "victim@example.com", "password": "wrong"}, format="json").status_code
            for _ in range(4)
        ]
        self.assertEqual(codes, [400, 400, 400, 429])

    def test_login_attempts_are_throttled_per_email_across_ips(self):
        self.set_rates(login="1000/minute", login_email="2/hour")
        codes = [
            self.client.post(
                reverse("login"),
                {"email": "Victim@Example.com", "password": "wrong"},
                format="json",
                REMOTE_ADDR=f"203.0.113.{i}",
            ).status_code
            for i in range(3)
        ]
        self.assertEqual(codes, [400, 400, 429])

    def test_password_reset_requests_are_throttled_for_authenticated_callers(self):
        self.set_rates(sensitive="2/hour", sensitive_email="1000/hour")
        codes = [
            self.client.post(reverse("password-reset-request"), {"email": f"x{i}@example.com"}, format="json").status_code
            for i in range(3)
        ]
        self.assertEqual(codes, [200, 200, 429])


class PurgeExpiredAuthTokensTests(APITestCase):
    def test_purges_expired_jwts_and_old_account_tokens_only(self):
        from datetime import timedelta

        from django.utils import timezone
        from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

        from .tasks import purge_expired_auth_tokens

        user = User.objects.create_user(email="purge@example.com", password="x-Strong-pass-1")
        now = timezone.now()
        old = OutstandingToken.objects.create(user=user, jti="old", token="t1", expires_at=now - timedelta(hours=1))
        BlacklistedToken.objects.create(token=old)
        OutstandingToken.objects.create(user=user, jti="live", token="t2", expires_at=now + timedelta(hours=1))
        for i, expires in enumerate((now - timedelta(days=40), now - timedelta(days=1))):
            AccountToken.objects.create(
                user=user, purpose=AccountToken.Purpose.VERIFY_EMAIL,
                token_hash=f"{i:064d}", expires_at=expires,
            )
        purge_expired_auth_tokens()
        self.assertEqual(list(OutstandingToken.objects.values_list("jti", flat=True)), ["live"])
        self.assertFalse(BlacklistedToken.objects.exists())
        self.assertEqual(AccountToken.objects.count(), 1)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    FRONTEND_URL="https://app.example.test/",
)
class AccountEmailContentTests(SimpleTestCase):
    """Verification and reset emails carry a working SPA link and an HTML part."""

    def send(self, purpose, email="Jane+ops@example.com"):
        from .emails import send_account_token_email

        mail.outbox.clear()
        user = User(email=email)
        send_account_token_email(user=user, raw_token="tok-123_abc", purpose=purpose)
        return mail.outbox[0]

    def test_verification_email_links_to_spa_with_encoded_email(self):
        message = self.send(AccountToken.Purpose.VERIFY_EMAIL)
        link = "https://app.example.test/verify-email?email=Jane%2Bops%40example.com&token=tok-123_abc"
        self.assertIn(link, message.body)
        self.assertIn("token in the PlusOps API: tok-123_abc", message.body)
        html, mimetype = message.alternatives[0]
        self.assertEqual(mimetype, "text/html")
        self.assertIn(link.replace("&", "&amp;"), html)

    def test_reset_email_links_to_reset_page(self):
        message = self.send(AccountToken.Purpose.RESET_PASSWORD)
        self.assertIn(
            "https://app.example.test/reset-password?email=Jane%2Bops%40example.com&token=tok-123_abc",
            message.body,
        )
        self.assertEqual(message.alternatives[0][1], "text/html")

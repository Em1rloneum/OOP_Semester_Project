"""Registration, login and logout."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from tracker.models import Account, CashAccount

User = get_user_model()


class RegistrationTests(TestCase):
    def data(self, **overrides):
        data = {
            "first_name": "Sam",
            "username": "sam",
            "email": "sam@example.com",
            "password1": "Very-strong-pass-1",
            "password2": "Very-strong-pass-1",
        }
        data.update(overrides)
        return data

    def test_register_logs_in_and_creates_starter_wallet(self):
        response = self.client.post(reverse("register"), self.data())
        self.assertRedirects(response, reverse("dashboard"))
        user = User.objects.get(username="sam")
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)
        wallet = Account.objects.get(owner=user)
        self.assertIsInstance(wallet, CashAccount)

    def test_mismatched_passwords_show_error(self):
        response = self.client.post(reverse("register"), self.data(password2="different-pass-2"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("password2", response.context["form"].errors)
        self.assertFalse(User.objects.filter(username="sam").exists())

    def test_duplicate_email_is_rejected(self):
        User.objects.create_user("other", "sam@example.com", "x")
        response = self.client.post(reverse("register"), self.data(email="SAM@example.com"))
        self.assertIn("email", response.context["form"].errors)


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("kim", "kim@example.com", "Very-strong-pass-1")

    def test_login_and_logout(self):
        response = self.client.post(reverse("login"), {"username": "kim", "password": "Very-strong-pass-1"})
        self.assertRedirects(response, reverse("dashboard"))
        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("home"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_wrong_password_shows_error(self):
        response = self.client.post(reverse("login"), {"username": "kim", "password": "nope"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].non_field_errors())

    def test_logged_in_user_skips_landing_page(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(reverse("home")), reverse("dashboard"))


class ProfileTests(TestCase):
    def test_profile_requires_login(self):
        url = reverse("profile")
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_sidebar_opens_the_signed_in_users_profile(self):
        user = User.objects.create_user("sam", "sam@example.com", first_name="Sam", last_name="Lee")
        other = User.objects.create_user("other", "other@example.com", is_staff=True)
        self.client.force_login(user)
        self.assertContains(self.client.get(reverse("dashboard")), 'aria-label="View profile for Sam"')
        response = self.client.get(reverse("profile"), {"user": other.pk})
        for value in ("Sam Lee", "sam@example.com", "Member since", "<dd>sam</dd>", "<dd>Member</dd>"):
            self.assertContains(response, value)
        self.assertNotContains(response, other.email)
        self.client.force_login(other)
        response = self.client.get(reverse("profile"))
        self.assertContains(response, "<dd>Administrator</dd>")
        self.assertContains(response, "<dd>Not provided</dd>")

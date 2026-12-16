"""The interface can be switched between English and Russian."""

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from .helpers import TrackerTestMixin


class LanguageSwitchTests(TrackerTestMixin, TestCase):
    def switch_to(self, code, next_url="/"):
        return self.client.post(reverse("set_language"), {"language": code, "next": next_url})

    def test_english_is_the_default(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, '<html lang="en">')
        self.assertContains(response, 'value="ru"')

    def test_switching_to_russian_is_remembered(self):
        response = self.switch_to("ru", next_url=reverse("login"))
        self.assertRedirects(response, reverse("login"), fetch_redirect_response=False)
        self.assertEqual(self.client.cookies[settings.LANGUAGE_COOKIE_NAME].value, "ru")

        page = self.client.get(reverse("login"))
        self.assertContains(page, '<html lang="ru">')
        self.assertContains(page, 'aria-label="Язык"')

    def test_browser_language_is_used_when_nothing_was_chosen(self):
        response = self.client.get(reverse("home"), HTTP_ACCEPT_LANGUAGE="ru-RU,ru;q=0.9")
        self.assertContains(response, '<html lang="ru">')

    def test_switch_is_shown_in_the_app_sidebar(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, 'class="sidebar-lang"')
        self.assertContains(response, reverse("set_language"))

    def test_unknown_language_is_ignored(self):
        self.switch_to("xx")
        response = self.client.get(reverse("home"))
        self.assertContains(response, '<html lang="en">')


class RussianPageTests(TrackerTestMixin, TestCase):
    """Pages render their text in Russian once Russian is chosen."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "ru"

    def test_sidebar_navigation(self):
        response = self.client.get(reverse("dashboard"))
        for text in ("Новая операция", "Операции", "Бюджеты", "Счета", "Категории", "Выйти"):
            self.assertContains(response, text)
        self.assertNotContains(response, "Log out")

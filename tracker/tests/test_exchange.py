"""Automatic currency conversion, standard display currency, and cumulative reporting tests."""

import json
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from tracker.currencies import CURRENCIES
from tracker.domain.exceptions import BusinessRuleError
from tracker.domain.exchange import (
    CACHE_KEY,
    CurrencyConverter,
    LiveExchangeRateProvider,
    StaticExchangeRateProvider,
)
from tracker.domain.reports import MonthlySummary
from tracker.domain.services import TransactionService
from tracker.models import (
    Account,
    Budget,
    CashAccount,
    Transaction,
    UserPreference,
    get_user_base_currency,
    set_user_base_currency,
)

from .helpers import D, TrackerTestMixin

User = get_user_model()


class CurrencyConverterTests(TestCase):
    def test_every_supported_iso_currency_has_a_usd_rate(self):
        converter = CurrencyConverter(StaticExchangeRateProvider())
        for code, _name in CURRENCIES:
            rate = converter.rate(code, "USD")
            self.assertGreater(rate, 0, code)
            back = converter.rate("USD", code)
            self.assertGreater(back, 0, code)

    def test_converts_between_any_currencies_via_usd(self):
        provider = StaticExchangeRateProvider(
            {
                "USD": D("1"),
                "KGS": D("87.50"),
                "PKR": D("280.00"),
                "INR": D("85.00"),
                "JPY": D("150.00"),
            }
        )
        converter = CurrencyConverter(provider)

        self.assertEqual(converter.convert(D("875"), "KGS", "USD"), D("10.00"))
        self.assertEqual(converter.convert(D("2800"), "PKR", "USD"), D("10.00"))
        self.assertEqual(converter.convert(D("850"), "INR", "USD"), D("10.00"))
        self.assertEqual(converter.convert(D("10"), "USD", "JPY"), D("1500"))
        # Cross-conversion via USD: 875 KGS = 10 USD = 2800 PKR
        self.assertEqual(converter.convert(D("875"), "KGS", "PKR"), D("2800.00"))
        self.assertEqual(converter.rate("USD", "USD"), D("1"))

    def test_unknown_currency_raises_business_rule_error(self):
        converter = CurrencyConverter(StaticExchangeRateProvider())
        with self.assertRaises(BusinessRuleError):
            converter.rate("ZZZ", "USD")

    def test_live_provider_falls_back_when_offline(self):
        cache.delete(CACHE_KEY)
        provider = LiveExchangeRateProvider(url="http://127.0.0.1:9/unreachable", timeout=0.1)
        with patch.object(LiveExchangeRateProvider, "_fetch_live", return_value={}):
            rates = provider.get_usd_rates()
        self.assertEqual(rates["USD"], D("1"))
        self.assertIn("KGS", rates)
        self.assertIn("PKR", rates)
        self.assertIn("INR", rates)
        cache.delete(CACHE_KEY)


class MultiCurrencyTransactionTests(TrackerTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)

    def test_transaction_form_converts_kgs_pkr_and_inr_into_usd_account(self):
        for code, amount, desc in [
            ("KGS", "874.85", "Bishkek market"),
            ("PKR", "2768.00", "Karachi dinner"),
            ("INR", "922.73", "Delhi coffee"),
        ]:
            response = self.client.post(
                reverse("transaction-create"),
                {
                    "kind": "expense",
                    "amount": amount,
                    "currency": code,
                    "date": self.today.isoformat(),
                    "description": desc,
                    "account": self.bank.pk,
                    "category": self.groceries.pk,
                    "tags_text": "",
                    "note": "",
                },
            )
            self.assertEqual(response.status_code, 302, code)

        txns = {t.description: t for t in Transaction.objects.filter(owner=self.user)}
        self.assertEqual(len(txns), 3)
        for desc, code in [
            ("Bishkek market", "KGS"),
            ("Karachi dinner", "PKR"),
            ("Delhi coffee", "INR"),
        ]:
            txn = txns[desc]
            self.assertTrue(txn.is_converted)
            self.assertEqual(txn.original_currency, code)
            self.assertEqual(txn.amount, D("10.00"))
            self.assertIsNotNone(txn.exchange_rate)

        # $500 opening balance - $30 total converted expenses = $470.00
        self.assertEqual(self.refresh(self.bank).balance, D("470.00"))

        # Detail view displays original currency & conversion details
        detail = self.client.get(txns["Bishkek market"].get_absolute_url())
        self.assertContains(detail, "KGS 874.85")
        self.assertContains(detail, "USD $10.00")

    def test_foreign_currency_transaction_respects_usd_budget(self):
        self.make_budget(5, Budget.Policy.STRICT, category=self.groceries, currency="USD")
        response = self.client.post(
            reverse("transaction-create"),
            {
                "kind": "expense",
                "amount": "874.85",
                "currency": "KGS",
                "date": self.today.isoformat(),
                "description": "Large market run",
                "account": self.bank.pk,
                "category": self.groceries.pk,
                "tags_text": "",
                "note": "",
            },
        )
        # ~$10 > $5 strict USD budget -> blocked until reason is given
        self.assertEqual(response.status_code, 200)
        self.assertIn("budget_reason", response.context["form"].errors)
        self.assertEqual(Transaction.objects.count(), 0)

    def test_foreign_currency_precision_is_validated_for_entered_currency(self):
        response = self.client.post(
            reverse("transaction-create"),
            {
                "kind": "expense",
                "amount": "100.5",
                "currency": "JPY",
                "date": self.today.isoformat(),
                "description": "Tokyo snack",
                "account": self.bank.pk,
                "category": self.eating_out.pk,
                "tags_text": "",
                "note": "",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("amount", response.context["form"].errors)
        self.assertContains(response, "whole units")

    def test_editing_description_preserves_original_rate_and_amount(self):
        txn = Transaction(
            owner=self.user,
            account=self.bank,
            category=self.groceries,
            kind="expense",
            original_amount=D("874.85"),
            original_currency="KGS",
            description="Initial",
            date=self.today,
        )
        TransactionService(self.user).record(txn)
        saved_rate = txn.exchange_rate
        saved_amount = txn.amount

        response = self.client.post(
            reverse("transaction-update", args=[txn.pk]),
            {
                "kind": "expense",
                "amount": "874.85",
                "currency": "KGS",
                "date": self.today.isoformat(),
                "description": "Renamed",
                "account": self.bank.pk,
                "category": self.groceries.pk,
                "tags_text": "",
                "note": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        txn.refresh_from_db()
        self.assertEqual(txn.description, "Renamed")
        self.assertEqual(txn.amount, saved_amount)
        self.assertEqual(txn.exchange_rate, saved_rate)

    def test_exchange_rate_endpoint_returns_live_preview(self):
        response = self.client.get(
            reverse("exchange-rate"), {"from": "KGS", "to": "USD", "amount": "874.85"}
        )
        self.assertEqual(response.status_code, 200)
        payload = json.loads(response.content)
        self.assertEqual(payload["from"], "KGS")
        self.assertEqual(payload["to"], "USD")
        self.assertEqual(payload["converted"], "10.00")
        self.assertFalse(payload["same_currency"])

        bad = self.client.get(reverse("exchange-rate"), {"from": "BAD", "to": "USD"})
        self.assertEqual(bad.status_code, 400)


class StandardCurrencyAndCumulativeDashboardTests(TrackerTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)

    def test_dashboard_combines_usd_kgs_pkr_and_inr_into_one_cumulative_total(self):
        kgs_wallet = CashAccount.objects.create(
            owner=self.user, name="Som wallet", currency="KGS", balance=D("10000")
        )
        pkr_wallet = CashAccount.objects.create(
            owner=self.user, name="Rupee wallet", currency="PKR", balance=D("20000")
        )
        inr_wallet = CashAccount.objects.create(
            owner=self.user, name="INR wallet", currency="INR", balance=D("10000")
        )

        # Spend $10 from USD cash + ~$10 each in KGS, PKR, INR = ~$40 total
        self.record("10.00", account=self.cash, description="USD coffee")
        self.record("874.85", account=kgs_wallet, description="Som groceries")
        self.record("2767.99", account=pkr_wallet, description="PKR groceries")
        self.record("922.73", account=inr_wallet, description="INR groceries")

        response = self.client.get(reverse("dashboard"))
        summary = response.context["summary"]
        self.assertEqual(summary.display_currency, "USD")
        self.assertEqual(len(summary.currency_summaries), 1)
        self.assertEqual(summary.total_expenses, D("40.00"))
        self.assertEqual(summary.converted_from_currencies, ["INR", "KGS", "PKR"])
        self.assertContains(response, "<h2>USD overview</h2>")
        self.assertContains(response, "USD $40.00")
        self.assertNotContains(response, "<h2>KGS overview</h2>")
        self.assertNotContains(response, "<h2>PKR overview</h2>")
        self.assertNotContains(response, "<h2>INR overview</h2>")

    def test_user_can_change_standard_currency_in_settings(self):
        # Home page does not clutter the overview with currency setup or switcher controls
        first = self.client.get(reverse("dashboard"))
        self.assertNotContains(first, "Choose your standard currency")
        self.assertNotContains(first, "Change currency")

        # Settings page displays and allows changing the standard currency (without profile details)
        settings_page = self.client.get(reverse("settings"))
        self.assertContains(settings_page, "Current standard currency: USD")
        self.assertContains(settings_page, "Save standard currency")
        self.assertNotContains(settings_page, "Member since")

        # Update to KGS from Settings
        post = self.client.post(
            reverse("base-currency-update"),
            {"base_currency": "KGS", "next": reverse("settings")},
        )
        self.assertRedirects(post, reverse("settings"))
        self.assertEqual(get_user_base_currency(self.user), "KGS")
        self.assertTrue(UserPreference.objects.get(user=self.user).currency_confirmed)

        # Home page renders cumulative overview in the updated standard currency
        self.record("10.00", account=self.cash)
        after = self.client.get(reverse("dashboard"))
        self.assertContains(after, "<h2>KGS overview</h2>")
        self.assertEqual(after.context["summary"].display_currency, "KGS")
        self.assertEqual(after.context["summary"].total_expenses, D("874.85"))

        # Updated currency appears on Settings, while Profile shows user details only
        updated_settings = self.client.get(reverse("settings"))
        self.assertContains(updated_settings, "Current standard currency: KGS")
        profile = self.client.get(reverse("profile"))
        self.assertContains(profile, "Member since")
        self.assertNotContains(profile, "Save standard currency")

    def test_registration_lets_user_choose_initial_standard_currency(self):
        self.client.logout()
        response = self.client.post(
            reverse("register"),
            {
                "first_name": "Ali",
                "username": "ali_kgs",
                "email": "ali@example.com",
                "base_currency": "KGS",
                "password1": "Very-strong-pass-1",
                "password2": "Very-strong-pass-1",
            },
        )
        self.assertRedirects(response, reverse("dashboard"))
        user = User.objects.get(username="ali_kgs")
        self.assertEqual(get_user_base_currency(user), "KGS")
        self.assertTrue(user.preference.currency_confirmed)
        wallet = Account.objects.get(owner=user)
        self.assertEqual(wallet.currency, "KGS")

        # Confirmed during registration -> no redundant setup card on dashboard
        dashboard = self.client.get(reverse("dashboard"))
        self.assertNotContains(dashboard, "Choose your standard currency")
        self.assertContains(dashboard, "<h2>KGS overview</h2>")

    def test_switching_standard_currency_recalculates_cumulative_accounts_summary(self):
        CashAccount.objects.create(owner=self.user, name="Som cash", currency="KGS", balance=D("874.85"))
        set_user_base_currency(self.user, "USD")

        response = self.client.get(reverse("account-list"))
        totals = response.context["currency_totals"]
        self.assertEqual(len(totals), 1)
        self.assertEqual(totals[0]["currency"], "USD")
        # Wallet ($100) + Bank ($500) + Card ($0) + Som cash ($10) = $610.00
        self.assertEqual(totals[0]["net_worth"], D("610.00"))

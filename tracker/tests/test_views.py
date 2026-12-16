"""View tests: CRUD, validation, access control, search and export."""

import json
from datetime import timedelta

from django.test import TestCase
from django.urls import reverse

from tracker.models import Account, Budget, Category, Transaction

from .helpers import D, TrackerTestMixin


class AccessControlTests(TrackerTestMixin, TestCase):
    def test_anonymous_users_are_redirected_to_login(self):
        for name in ["dashboard", "transaction-list", "transaction-create", "account-list", "budget-list", "manage-dashboard"]:
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302, name)
            self.assertIn(reverse("login"), response.url)

    def test_anonymous_post_cannot_create_records(self):
        self.client.post(reverse("account-create"), {"name": "Hack", "kind": "cash", "credit_limit": "0", "opening_balance": "5"})
        self.assertFalse(Account.objects.filter(name="Hack").exists())

    def test_users_cannot_see_or_edit_other_users_records(self):
        txn = self.record("10")
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("transaction-detail", args=[txn.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("transaction-update", args=[txn.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("transaction-delete", args=[txn.pk])).status_code, 404)
        self.assertTrue(Transaction.objects.filter(pk=txn.pk).exists())

    def test_admin_panel_is_staff_only(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("manage-dashboard")).status_code, 403)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("manage-dashboard")).status_code, 200)

    def test_regular_users_cannot_edit_default_categories(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("category-update", args=[self.groceries.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("default-category-update", args=[self.groceries.pk])).status_code, 403)


class TransactionCrudTests(TrackerTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)

    def form_data(self, **overrides):
        data = {
            "kind": "expense",
            "amount": "25.50",
            "date": self.today.isoformat(),
            "description": "Groceries run",
            "account": self.cash.pk,
            "category": self.groceries.pk,
            "tags_text": "Food, weekly",
            "note": "",
        }
        data.update(overrides)
        return data

    def test_account_select_is_styled_like_the_other_fields(self):
        response = self.client.get(reverse("transaction-create"))
        self.assertContains(response, '<select name="account" class="input select"', html=False)

    def test_create_and_retrieve_transaction(self):
        response = self.client.post(reverse("transaction-create"), self.form_data(), follow=True)
        txn = Transaction.objects.get()
        self.assertRedirects(response, txn.get_absolute_url())
        self.assertContains(response, "Groceries run")
        self.assertEqual(sorted(txn.tags.values_list("name", flat=True)), ["food", "weekly"])
        self.assertEqual(Account.objects.get(pk=self.cash.pk).balance, D("74.50"))

        detail = self.client.get(txn.get_absolute_url())
        self.assertContains(detail, "-USD $25.50")

    def test_invalid_submission_shows_errors_and_saves_nothing(self):
        response = self.client.post(
            reverse("transaction-create"),
            self.form_data(amount="-3", description="", category=self.salary.pk),
        )
        self.assertEqual(response.status_code, 200)
        form = response.context["form"]
        self.assertIn("amount", form.errors)
        self.assertIn("description", form.errors)
        self.assertContains(response, "Please fix the highlighted fields")
        self.assertEqual(Transaction.objects.count(), 0)

    def test_business_rule_error_is_shown_on_the_form(self):
        response = self.client.post(reverse("transaction-create"), self.form_data(amount="500"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("Not enough cash", str(response.context["form"].errors["amount"]))
        self.assertEqual(Transaction.objects.count(), 0)

    def test_budget_warning_is_shown_as_message(self):
        self.make_budget(20, Budget.Policy.WARNING)
        response = self.client.post(reverse("transaction-create"), self.form_data(), follow=True)
        messages = [str(m) for m in response.context["messages"]]
        self.assertTrue(any("over your Groceries budget" in m for m in messages))

    def test_strict_expense_can_be_retried_with_a_reason(self):
        self.make_budget(20, Budget.Policy.STRICT)
        url = reverse("transaction-create")
        response = self.client.post(url, self.form_data(budget_reason="   "))
        self.assertIn("budget_reason", response.context["form"].errors)
        self.assertContains(response, 'class="budget-reason" open')
        self.assertFalse(Transaction.objects.exists())
        self.assertContains(response, 'href="#id_budget_reason"')
        self.assertContains(response, 'id="id_budget_reason_error"')
        self.assertFalse(self.user.tag_set.exists())
        self.assertEqual(self.refresh(self.cash).balance, D("100"))

        reason = "Extra food for a family visit."
        response = self.client.post(url, self.form_data(budget_reason=reason), follow=True)
        txn = Transaction.objects.get()
        self.assertRedirects(response, txn.get_absolute_url())
        self.assertContains(response, reason)
        self.assertEqual(txn.budget_reason, reason)
        self.assertEqual(self.refresh(self.cash).balance, D("74.50"))
        budgets = self.client.get(reverse("budget-list"))
        self.assertContains(budgets, '<span class="text-expense">USD $5.50 over</span>', html=True)

    def test_update_transaction(self):
        txn = self.record("10", account=self.cash)
        response = self.client.post(
            reverse("transaction-update", args=[txn.pk]), self.form_data(amount="30", description="Edited")
        )
        self.assertRedirects(response, txn.get_absolute_url())
        txn.refresh_from_db()
        self.assertEqual((txn.amount, txn.description), (D("30.00"), "Edited"))
        self.assertEqual(Account.objects.get(pk=self.cash.pk).balance, D("70.00"))

    def test_delete_asks_for_confirmation_first(self):
        txn = self.record("10", account=self.cash)
        confirm = self.client.get(reverse("transaction-delete", args=[txn.pk]))
        self.assertContains(confirm, "Delete this transaction?")
        self.assertTrue(Transaction.objects.filter(pk=txn.pk).exists())

        response = self.client.post(reverse("transaction-delete", args=[txn.pk]))
        self.assertRedirects(response, reverse("transaction-list"))
        self.assertFalse(Transaction.objects.filter(pk=txn.pk).exists())
        self.assertEqual(Account.objects.get(pk=self.cash.pk).balance, D("100.00"))


class OtherCrudTests(TrackerTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)

    def test_create_account_with_opening_balance(self):
        self.client.post(
            reverse("account-create"),
            {
                "name": "Savings",
                "kind": "bank",
                "currency": Account.Currency.EUR,
                "credit_limit": "0",
                "opening_balance": "250",
            },
        )
        account = Account.objects.get(name="Savings")
        self.assertEqual(
            (type(account).__name__, account.balance, account.currency),
            ("BankAccount", D("250.00"), Account.Currency.EUR),
        )

    def test_currency_picker_includes_all_codes_and_is_searchable(self):
        response = self.client.get(reverse("account-create"))
        currency_choices = dict(Account.Currency.choices)

        self.assertEqual(len(currency_choices), 157)
        self.assertIn("AFN", currency_choices)
        self.assertIn("ZWG", currency_choices)
        self.assertContains(response, 'data-searchable-select="true"')
        self.assertContains(response, "Afghani")
        self.assertContains(response, "Zimbabwe Gold")

    def test_account_currency_cannot_change_after_transactions_exist(self):
        self.record("10", account=self.cash)
        response = self.client.post(
            reverse("account-update", args=[self.cash.pk]),
            {
                "name": self.cash.name,
                "kind": self.cash.kind,
                "currency": Account.Currency.KZT,
                "credit_limit": "0",
            },
        )
        self.assertIn("currency", response.context["form"].errors)
        self.assertEqual(Account.objects.get(pk=self.cash.pk).currency, Account.Currency.USD)

    def test_account_type_change_uses_the_selected_proxy_type(self):
        response = self.client.post(
            reverse("account-update", args=[self.cash.pk]),
            {
                "name": self.cash.name,
                "kind": Account.Kind.BANK,
                "currency": Account.Currency.USD,
                "credit_limit": "0",
            },
        )

        self.assertEqual(response.status_code, 302)
        changed = Account.objects.get(pk=self.cash.pk)
        self.assertEqual(changed.kind, Account.Kind.BANK)
        self.assertEqual(type(changed).__name__, "BankAccount")

    def test_account_form_rejects_fractional_amount_for_zero_decimal_currency(self):
        response = self.client.post(
            reverse("account-create"),
            {
                "name": "Yen cash",
                "kind": Account.Kind.BANK,
                "currency": Account.Currency.JPY,
                "credit_limit": "0",
                "opening_balance": "100.5",
            },
        )

        self.assertIn("opening_balance", response.context["form"].errors)
        self.assertFalse(Account.objects.filter(name="Yen cash").exists())

    def test_account_form_rejects_duplicate_name_and_cash_limit(self):
        response = self.client.post(
            reverse("account-create"),
            {"name": "wallet", "kind": "cash", "credit_limit": "50", "opening_balance": "0"},
        )
        form = response.context["form"]
        self.assertIn("name", form.errors)
        self.assertIn("credit_limit", form.errors)

    def test_balance_cannot_be_edited_directly(self):
        self.client.post(
            reverse("account-update", args=[self.cash.pk]),
            {"name": "Wallet", "kind": "cash", "credit_limit": "0", "balance": "9999"},
        )
        self.assertEqual(Account.objects.get(pk=self.cash.pk).balance, D("100.00"))

    def test_deleting_account_in_use_shows_error(self):
        self.record("5", account=self.cash)
        response = self.client.post(reverse("account-delete", args=[self.cash.pk]), follow=True)
        self.assertTrue(Account.objects.filter(pk=self.cash.pk).exists())
        self.assertContains(response, "still has transactions")

    def test_budget_form_exposes_the_currency_on_create_and_edit(self):
        create = self.client.get(reverse("budget-create"))
        self.assertContains(create, 'name="currency"')
        response = self.client.post(reverse("budget-create"), {
            "category": self.groceries.pk, "month": self.month.strftime("%Y-%m"),
            "currency": "KWD", "limit": "10.125", "policy": "strict",
        })
        self.assertEqual(response.status_code, 302)
        budget = Budget.objects.get(owner=self.user)
        edit = self.client.get(reverse("budget-update", args=[budget.pk]))
        self.assertEqual(edit.context["form"]["currency"].value(), "KWD")
        self.assertContains(edit, 'step="0.001"')

    def test_category_crud(self):
        self.client.post(reverse("category-create"), {"name": "Books", "kind": "expense", "icon": "book", "color": "#123456"})
        category = Category.objects.get(name="Books")
        self.assertEqual(category.owner, self.user)
        self.assertEqual(category.icon, "book")
        self.client.post(reverse("category-update", args=[category.pk]), {"name": "Novels", "kind": "expense", "icon": "graduation-cap", "color": "#123456"})
        category.refresh_from_db()
        self.assertEqual((category.name, category.icon), ("Novels", "graduation-cap"))
        self.client.post(reverse("category-delete", args=[category.pk]))
        self.assertFalse(Category.objects.filter(pk=category.pk).exists())

    def test_category_icon_form_offers_svg_icon_picker(self):
        response = self.client.get(reverse("category-create"))

        self.assertContains(response, 'data-icon-picker')
        self.assertContains(response, 'value="cart"')
        self.assertContains(response, '<svg class="icon')
        self.assertNotContains(response, "emoji")

    def test_invalid_category_colour_is_rejected(self):
        response = self.client.post(reverse("category-create"), {"name": "X", "kind": "expense", "icon": "tag", "color": "red"})
        self.assertIn("color", response.context["form"].errors)

    def test_budget_create_and_duplicate_prevention(self):
        data = {"category": self.groceries.pk, "month": self.today.strftime("%Y-%m"), "limit": "200", "policy": "strict"}
        self.client.post(reverse("budget-create"), data)
        budget = Budget.objects.get()
        self.assertEqual((budget.month, budget.limit), (self.month, D("200.00")))
        response = self.client.post(reverse("budget-create"), data)
        self.assertIn("category", response.context["form"].errors)
        self.assertEqual(Budget.objects.count(), 1)

        data["currency"] = Account.Currency.KZT
        response = self.client.post(reverse("budget-create"), data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Budget.objects.count(), 2)

    def test_staff_can_manage_default_categories(self):
        self.client.force_login(self.staff)
        self.client.post(reverse("default-category-create"), {"name": "Travel", "kind": "expense", "icon": "plane", "color": "#0088FF"})
        self.assertTrue(Category.objects.filter(owner=None, name="Travel", icon="plane").exists())

    def test_default_categories_and_dashboard_use_vector_icons_without_emojis(self):
        self.record("25")
        self.make_budget(100)
        for category in Category.objects.filter(owner=None):
            self.assertRegex(category.icon, r"^[a-z0-9-]+$")
        response = self.client.get(reverse("dashboard"))
        self.assertNotContains(response, "👋")
        self.assertNotContains(response, "🛒")
        self.assertContains(response, '<svg class="icon')

    def test_pages_render(self):
        self.record("12")
        budget = self.make_budget(100)
        for url in [
            reverse("dashboard"),
            reverse("dashboard") + "?month=2020-01",
            reverse("dashboard") + "?month=garbage",
            reverse("account-list"),
            reverse("account-detail", args=[self.cash.pk]),
            reverse("category-list"),
            reverse("budget-list"),
            reverse("budget-update", args=[budget.pk]),
            reverse("transaction-create"),
        ]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_spending_chart_lists_every_category_and_links_to_its_month(self):
        for index in range(7):
            category = Category.objects.create(owner=self.user, name=f"Sample {index}", kind="expense")
            self.record("1", category=category, day=self.previous_month())
        month = self.previous_month()
        response = self.client.get(reverse("dashboard"), {"month": month.strftime("%Y-%m")})
        self.assertContains(response, 'class="legend-name"', count=7)
        self.assertContains(response, '<span>Spent · USD</span>')
        self.assertContains(response, '<strong>$7.00</strong>')
        self.assertContains(response, f'kind=expense&amp;date_from={month}&amp;date_to={self.month - timedelta(days=1)}')

    def test_dashboard_combines_totals_into_users_standard_currency(self):
        kzt = Account.objects.create(
            owner=self.user,
            name="Tenge bank",
            kind=Account.Kind.BANK,
            currency=Account.Currency.KZT,
            balance=D("5000"),
        )
        self.record("10", account=self.cash)
        self.record("1000", account=kzt)

        response = self.client.get(reverse("dashboard"))
        summary = response.context["summary"]
        self.assertEqual(len(summary.currency_summaries), 1)
        self.assertEqual(summary.display_currency, Account.Currency.USD)
        self.assertGreater(summary.total_expenses, D("10.00"))
        self.assertIn("KZT", summary.converted_from_currencies)
        self.assertNotContains(response, "<h2>KZT overview</h2>")
        self.assertContains(response, "<h2>USD overview</h2>")


class SearchAndExportTests(TrackerTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)
        self.coffee = self.record("4.50", description="Morning coffee", category=self.eating_out)
        self.rent = self.record("300", description="Rent payment")
        self.salary_txn = self.record("2000", kind="income", description="Salary")

    def list_descriptions(self, **params):
        response = self.client.get(reverse("transaction-list"), params)
        return response, [t.description for t in response.context["transactions"]]

    def test_search_by_description(self):
        _, found = self.list_descriptions(q="coffee")
        self.assertEqual(found, ["Morning coffee"])

    def test_filter_by_kind_and_amount(self):
        _, found = self.list_descriptions(kind="expense", min_amount="100")
        self.assertEqual(found, ["Rent payment"])

    def test_currency_filter_keeps_totals_in_that_currency(self):
        kzt = Account.objects.create(
            owner=self.user,
            name="Tenge bank",
            kind=Account.Kind.BANK,
            currency=Account.Currency.KZT,
            balance=D("5000"),
        )
        self.record("1000", account=kzt, description="Tenge groceries")
        response, found = self.list_descriptions(currency=Account.Currency.KZT)

        self.assertEqual(found, ["Tenge groceries"])
        self.assertEqual(response.context["totals"][0]["currency"], Account.Currency.KZT)
        self.assertEqual(response.context["totals"][0]["expense"], D("1000.00"))

    def test_sort_by_amount(self):
        _, found = self.list_descriptions(sort="-amount")
        self.assertEqual(found, ["Salary", "Rent payment", "Morning coffee"])

    def test_no_results_message(self):
        response, found = self.list_descriptions(q="does-not-exist")
        self.assertEqual(found, [])
        self.assertContains(response, "No transactions match your search")

    def test_invalid_filters_show_error_instead_of_crashing(self):
        response = self.client.get(reverse("transaction-list"), {"date_from": "2026-05-01", "date_to": "2026-01-01"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("date_to", response.context["form"].errors)

    def test_search_results_only_include_own_records(self):
        self.client.force_login(self.other)
        _, found = self.list_descriptions(q="coffee")
        self.assertEqual(found, [])

    def test_csv_export_respects_filters(self):
        response = self.client.get(reverse("transaction-export", args=["csv"]), {"q": "coffee"})
        self.assertEqual(response["Content-Type"], "text/csv")
        body = response.content.decode()
        self.assertIn("Morning coffee", body)
        self.assertNotIn("Rent payment", body)

    def test_json_export(self):
        response = self.client.get(reverse("transaction-export", args=["json"]))
        data = json.loads(response.content)
        self.assertEqual(len(data["transactions"]), 3)

    def test_unknown_export_format_is_404(self):
        self.assertEqual(self.client.get(reverse("transaction-export", args=["pdf"])).status_code, 404)

"""TransactionService: the business rules that protect balances and budgets."""

from django.test import TestCase

from tracker.domain.exceptions import (
    BudgetExceededError,
    BusinessRuleError,
    InsufficientFundsError,
    OwnershipError,
)
from tracker.domain.reports import MonthlySummary
from tracker.models import Account, Budget, CashAccount, Transaction

from .helpers import D, TrackerTestMixin


class RecordTests(TrackerTestMixin, TestCase):
    def test_expense_reduces_and_income_increases_balance(self):
        self.record("40", account=self.cash)
        self.record("15", account=self.cash, kind="income")
        self.assertEqual(self.refresh(self.cash).balance, D("75.00"))

    def test_cash_overspending_is_blocked_and_nothing_is_saved(self):
        with self.assertRaises(InsufficientFundsError):
            self.record("100.01", account=self.cash)
        self.assertEqual(Transaction.objects.count(), 0)
        self.assertEqual(self.refresh(self.cash).balance, D("100.00"))

    def test_credit_card_can_spend_up_to_limit_only(self):
        self.record("300", account=self.card)
        self.assertEqual(self.refresh(self.card).balance, D("-300.00"))
        with self.assertRaises(InsufficientFundsError):
            self.record("0.01", account=self.card)

    def test_strict_budget_requires_a_reason_above_the_limit(self):
        self.make_budget(50, Budget.Policy.STRICT)
        self.record("45")
        with self.assertRaises(BudgetExceededError):
            self.record("10")
        self.assertEqual(Transaction.objects.count(), 1)
        txn = self.make_txn("10")
        txn.budget_reason = "Bought groceries for a guest."
        self.service.record(txn)
        self.assertEqual(self.refresh(self.bank).balance, D("445"))

    def test_reason_cannot_override_available_funds(self):
        self.make_budget(5, Budget.Policy.STRICT)
        txn = self.make_txn("101", account=self.cash)
        txn.budget_reason = "Unexpected purchase"
        with self.assertRaises(InsufficientFundsError):
            self.service.record(txn)
        self.assertFalse(Transaction.objects.exists())

    def test_flexible_budget_allows_but_warns(self):
        self.make_budget(50, Budget.Policy.WARNING)
        self.record("60")
        self.assertEqual(len(self.service.warnings), 1)
        self.assertIn("over", self.service.warnings[0])

    def test_income_ignores_budgets(self):
        self.make_budget(1, Budget.Policy.STRICT)
        self.record("1000", kind="income")
        self.assertEqual(self.service.warnings, ())

    def test_cannot_use_another_users_account(self):
        foreign = CashAccount.objects.create(owner=self.other, name="Theirs", balance=D("100"))
        with self.assertRaises(OwnershipError):
            self.record("5", account=foreign)

    def test_category_type_must_match(self):
        with self.assertRaises(BusinessRuleError):
            self.service.record(self.make_txn("5", category=self.salary, kind="expense"))

    def test_budgets_are_applied_only_to_the_matching_currency(self):
        usd_budget = self.make_budget(20, Budget.Policy.STRICT)
        kzt = Account.objects.create(
            owner=self.user,
            name="Tenge account",
            kind=Account.Kind.BANK,
            currency=Account.Currency.KZT,
            balance=D("1000"),
        )
        kzt_budget = self.make_budget(
            500,
            Budget.Policy.STRICT,
            category=self.groceries,
            currency=Account.Currency.KZT,
        )

        self.record("100", account=kzt)
        self.assertEqual(usd_budget.spent, D("0.00"))
        self.assertEqual(kzt_budget.spent, D("100.00"))
        with self.assertRaises(BudgetExceededError):
            self.record("21", account=self.bank)

    def test_currency_minor_units_are_enforced_and_preserved(self):
        jpy = Account.objects.create(
            owner=self.user,
            name="Yen account",
            kind=Account.Kind.BANK,
            currency=Account.Currency.JPY,
            balance=D("100"),
        )
        kwd = Account.objects.create(
            owner=self.user,
            name="Dinar account",
            kind=Account.Kind.BANK,
            currency=Account.Currency.KWD,
            balance=D("100"),
        )
        clf = Account.objects.create(
            owner=self.user,
            name="Index account",
            kind=Account.Kind.BANK,
            currency=Account.Currency.CLF,
            balance=D("100"),
        )

        with self.assertRaises(BusinessRuleError):
            self.record("1.5", account=jpy)
        with self.assertRaises(BusinessRuleError):
            self.record("0.1254", account=kwd)
        self.record("1", account=jpy)
        self.record("0.125", account=kwd)
        self.record("0.1234", account=clf)

        self.assertEqual(self.refresh(jpy).balance, D("99"))
        self.assertEqual(self.refresh(kwd).balance, D("99.875"))
        self.assertEqual(self.refresh(clf).balance, D("99.8766"))
        self.assertEqual(jpy.format_money(D("1000")), "JPY ¥1,000")
        self.assertEqual(kwd.format_money(D("0.125")), "KWD 0.125")
        self.assertEqual(clf.format_money(D("0.1234")), "CLF 0.1234")


class UpdateAndDeleteTests(TrackerTestMixin, TestCase):
    def test_update_amount_adjusts_balance_by_difference(self):
        txn = self.record("30", account=self.cash)
        txn.amount = D("50")
        self.service.update(txn)
        self.assertEqual(self.refresh(self.cash).balance, D("50.00"))

    def test_moving_to_another_account_updates_both(self):
        txn = self.record("30", account=self.cash)
        txn.account = self.bank
        self.service.update(txn)
        self.assertEqual(self.refresh(self.cash).balance, D("100.00"))
        self.assertEqual(self.refresh(self.bank).balance, D("470.00"))

    def test_update_respects_strict_budget_without_double_counting(self):
        self.make_budget(100, Budget.Policy.STRICT)
        txn = self.record("90")
        txn.amount = D("100")
        self.service.update(txn)  # 100 <= 100, allowed
        txn.amount = D("101")
        with self.assertRaises(BudgetExceededError):
            self.service.update(txn)
        self.assertEqual(Transaction.objects.get(pk=txn.pk).amount, D("100.00"))
        txn.budget_reason = "Price changed at checkout"
        self.service.update(txn)
        self.assertEqual(self.refresh(self.bank).balance, D("399"))
        self.assertEqual(Transaction.objects.count(), 1)

    def test_delete_restores_balance(self):
        txn = self.record("30", account=self.cash)
        self.service.delete(txn)
        self.assertEqual(self.refresh(self.cash).balance, D("100.00"))
        self.assertFalse(Transaction.objects.filter(pk=txn.pk).exists())

    def test_deleting_spent_income_from_cash_is_blocked(self):
        income = self.record("50", account=self.cash, kind="income")   # balance 150
        self.record("140", account=self.cash)                           # balance 10
        with self.assertRaises(BusinessRuleError):
            self.service.delete(income)
        self.assertTrue(Transaction.objects.filter(pk=income.pk).exists())


class MonthlySummaryTests(TrackerTestMixin, TestCase):
    def test_totals_and_breakdown(self):
        self.record("1000", kind="income")
        self.record("60")
        self.record("40", category=self.eating_out)
        summary = MonthlySummary(self.user, self.today)

        self.assertEqual(summary.total_income, D("1000.00"))
        self.assertEqual(summary.total_expenses, D("100.00"))
        self.assertEqual(summary.net, D("900.00"))
        self.assertEqual(summary.savings_rate, 90)
        self.assertEqual([row["name"] for row in summary.spending_by_category], ["Groceries", "Eating Out"])
        self.assertEqual(summary.spending_by_category[0]["percent"], 60.0)
        self.assertTrue(summary.donut_gradient.startswith("conic-gradient("))
        self.assertEqual(len(summary.trend), 6)

    def test_summary_only_includes_own_data(self):
        CashAccount.objects.create(owner=self.other, name="Other", balance=D("100"))
        self.record("10")
        self.assertEqual(MonthlySummary(self.other, self.today).total_expenses, D("0.00"))

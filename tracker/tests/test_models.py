"""Model tests: inheritance, polymorphism, encapsulation, relationships and constraints."""

from datetime import date

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from tracker.domain.exceptions import InsufficientFundsError, RecordInUseError
from tracker.models import (
    Account,
    BankAccount,
    Budget,
    CashAccount,
    Category,
    CreditCardAccount,
    Tag,
    Transaction,
)

from .helpers import D, TrackerTestMixin


class AccountInheritanceTests(TrackerTestMixin, TestCase):
    def test_loading_base_account_returns_specialised_subclass(self):
        kinds = {a.name: type(a) for a in Account.objects.filter(owner=self.user)}
        self.assertEqual(kinds, {"Wallet": CashAccount, "Bank": BankAccount, "Card": CreditCardAccount})

    def test_proxy_managers_only_return_their_own_kind(self):
        self.assertEqual(list(CashAccount.objects.all()), [self.cash])
        self.assertEqual(list(CreditCardAccount.objects.all()), [self.card])

    def test_proxy_save_sets_kind_automatically(self):
        self.assertEqual(self.card.kind, Account.Kind.CREDIT)
        self.assertEqual(self.cash.kind, Account.Kind.CASH)


class AccountPolymorphismTests(TrackerTestMixin, TestCase):
    def test_available_funds_differs_per_account_type(self):
        self.assertEqual(self.cash.available_funds, D("100.00"))      # balance only
        self.assertEqual(self.bank.available_funds, D("700.00"))      # balance + overdraft
        self.assertEqual(self.card.available_funds, D("300.00"))      # credit limit left

    def test_cash_cannot_go_below_zero(self):
        self.assertFalse(self.cash.can_withdraw(D("100.01")))
        with self.assertRaises(InsufficientFundsError) as ctx:
            self.cash.withdraw(D("150"))
        self.assertIn("Not enough cash", str(ctx.exception))
        self.assertEqual(self.cash.balance, D("100.00"))  # unchanged

    def test_bank_can_use_overdraft(self):
        self.bank.withdraw(D("650"))
        self.assertEqual(self.bank.balance, D("-150.00"))
        with self.assertRaises(InsufficientFundsError):
            self.bank.withdraw(D("60"))

    def test_credit_card_tracks_debt_and_utilisation(self):
        self.card.withdraw(D("150"))
        self.assertEqual(self.card.amount_owed, D("150.00"))
        self.assertEqual(self.card.utilisation, 50)
        self.assertIn("credit limit", self.card.limit_description().lower())

    def test_deposit_and_withdraw_reject_non_positive_amounts(self):
        with self.assertRaises(ValueError):
            self.cash.deposit(D("0"))
        with self.assertRaises(ValueError):
            self.cash.withdraw(D("-5"))

    def test_cash_account_cannot_have_credit_limit(self):
        account = Account(owner=self.user, name="Pocket", kind=Account.Kind.CASH, credit_limit=D("10"))
        with self.assertRaises(ValidationError):
            account.full_clean()


class ConstraintTests(TrackerTestMixin, TestCase):
    def test_account_names_are_unique_per_user(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            CashAccount.objects.create(owner=self.user, name="Wallet")
        # ...but another user may use the same name
        CashAccount.objects.create(owner=self.other, name="Wallet")

    def test_transaction_amount_must_be_positive_in_database(self):
        txn = self.make_txn("1")
        txn.amount = D("-5")
        with self.assertRaises(IntegrityError), transaction.atomic():
            txn.save()

    def test_only_one_budget_per_category_and_month(self):
        self.make_budget(100)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_budget(200)

    def test_future_dates_are_rejected(self):
        txn = self.make_txn("10", day=date(self.today.year + 1, 1, 1))
        with self.assertRaises(ValidationError) as ctx:
            txn.full_clean()
        self.assertIn("date", ctx.exception.message_dict)

    def test_transaction_category_must_match_kind(self):
        txn = self.make_txn("10", category=self.salary, kind="expense")
        with self.assertRaises(ValidationError) as ctx:
            txn.full_clean()
        self.assertIn("category", ctx.exception.message_dict)


class RelationshipTests(TrackerTestMixin, TestCase):
    def test_related_objects_are_stored_and_retrieved(self):
        txn = self.record("12.50", account=self.cash, description="Bread")
        travel = Tag.objects.create(owner=self.user, name="travel")
        work = Tag.objects.create(owner=self.user, name="work")
        txn.tags.set([travel, work])

        saved = Transaction.objects.get(pk=txn.pk)
        self.assertEqual(saved.account, self.cash)                      # many-to-one
        self.assertEqual(saved.category, self.groceries)                # many-to-one
        self.assertEqual(set(saved.tags.values_list("name", flat=True)), {"travel", "work"})  # many-to-many
        self.assertIn(saved, self.cash.transactions.all())              # reverse relation
        self.assertIn(saved, travel.transactions.all())

    def test_category_in_use_cannot_be_deleted(self):
        own = Category.objects.create(owner=self.user, name="Books", kind="expense")
        self.record("5", category=own)
        with self.assertRaises(RecordInUseError):
            own.delete_safely()
        self.assertTrue(Category.objects.filter(pk=own.pk).exists())

    def test_account_with_transactions_cannot_be_deleted(self):
        self.record("5", account=self.cash)
        with self.assertRaises(RecordInUseError):
            self.cash.delete_safely()

    def test_unused_category_can_be_deleted(self):
        own = Category.objects.create(owner=self.user, name="Books", kind="expense")
        own.delete_safely()
        self.assertFalse(Category.objects.filter(pk=own.pk).exists())

    def test_default_categories_are_available_to_everyone(self):
        mine = Category.objects.create(owner=self.user, name="Books", kind="expense")
        self.assertIn(mine, Category.objects.available_to(self.user))
        self.assertNotIn(mine, Category.objects.available_to(self.other))
        self.assertIn(self.groceries, Category.objects.available_to(self.other))


class BudgetModelTests(TrackerTestMixin, TestCase):
    def test_month_is_normalised_to_first_day(self):
        budget = self.make_budget(100, month=self.today.replace(day=min(self.today.day, 28)))
        self.assertEqual(budget.month.day, 1)

    def test_spent_remaining_and_status(self):
        budget = self.make_budget(100)
        self.record("85")
        budget = Budget.objects.get(pk=budget.pk)
        self.assertEqual(budget.spent, D("85.00"))
        self.assertEqual(budget.remaining, D("15.00"))
        self.assertEqual(budget.percent_used, 85)
        self.assertEqual(budget.status, "warning")

    def test_budget_only_counts_its_own_category_and_month(self):
        budget = self.make_budget(100)
        self.record("30", category=self.eating_out)
        self.record("20", day=self.previous_month())
        self.assertEqual(Budget.objects.get(pk=budget.pk).spent, D("0.00"))

    def test_budget_requires_expense_category(self):
        budget = Budget(owner=self.user, category=self.salary, month=self.month, limit=D("10"))
        with self.assertRaises(ValidationError):
            budget.full_clean()

"""Shared test data builders."""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.utils import timezone

from tracker.domain.services import TransactionService
from tracker.models import Account, BankAccount, Budget, CashAccount, Category, CreditCardAccount, Transaction

User = get_user_model()
D = Decimal


class TrackerTestMixin:
    """Creates a user with one account of each type and a few categories."""

    password = "S3cure-pass-123"

    def setUp(self):
        super().setUp()
        self.today = timezone.localdate()
        self.month = self.today.replace(day=1)
        self.user = User.objects.create_user("alice", "alice@example.com", self.password, first_name="Alice")
        self.other = User.objects.create_user("bob", "bob@example.com", self.password)
        self.staff = User.objects.create_user("boss", "boss@example.com", self.password, is_staff=True)

        self.cash = CashAccount.objects.create(owner=self.user, name="Wallet", balance=D("100.00"))
        self.bank = BankAccount.objects.create(
            owner=self.user, name="Bank", balance=D("500.00"), credit_limit=D("200.00")
        )
        self.card = CreditCardAccount.objects.create(owner=self.user, name="Card", credit_limit=D("300.00"))

        self.groceries = Category.objects.get(owner=None, name="Groceries")
        self.eating_out = Category.objects.get(owner=None, name="Eating Out")
        self.salary = Category.objects.get(owner=None, name="Salary")

        self.service = TransactionService(self.user)

    # -- builders --------------------------------------------------------------
    def make_txn(self, amount, account=None, category=None, kind="expense", day=None, description="Test"):
        return Transaction(
            owner=self.user,
            account=account or self.bank,
            category=category or (self.groceries if kind == "expense" else self.salary),
            kind=kind,
            amount=D(str(amount)),
            date=day or self.today,
            description=description,
        )

    def record(self, amount, **kwargs):
        return self.service.record(self.make_txn(amount, **kwargs))

    def make_budget(
        self, limit, policy=Budget.Policy.WARNING, category=None, month=None, currency=Account.Currency.USD
    ):
        return Budget.objects.create(
            owner=self.user,
            category=category or self.groceries,
            month=month or self.month,
            currency=currency,
            limit=D(str(limit)),
            policy=policy,
        )

    def previous_month(self):
        return (self.month - timedelta(days=1)).replace(day=1)

    def refresh(self, account):
        """Reload an account from the database (it comes back as its subclass)."""
        return type(account).objects.get(pk=account.pk)

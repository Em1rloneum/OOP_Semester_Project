"""Database models for the BudgetWise expense tracker.

OOP highlights in this file (see docs/OOP_REPORT.md for the full explanation):

* Inheritance  - ``TimeStampedModel`` -> ``OwnedModel`` -> concrete models, and
                 the ``Account`` hierarchy (``CashAccount``, ``BankAccount``,
                 ``CreditCardAccount``) built with Django proxy models.
* Polymorphism - every account type answers ``available_funds``,
                 ``can_withdraw()`` and ``limit_description()`` differently.
* Encapsulation - ``Account.balance`` is not editable through forms; it only
                 changes through ``deposit()`` / ``withdraw()``. ``Budget``
                 exposes read-only properties (``spent``, ``remaining`` ...).
"""

from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.db.models import ProtectedError, Q, Sum
from django.urls import reverse
from django.utils import timezone
from django.utils.functional import cached_property
from django.utils.translation import gettext, gettext_noop
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from .domain.exceptions import InsufficientFundsError, RecordInUseError
from .domain.formatting import (
    currency_precision_message,
    format_currency,
    has_currency_precision,
    to_money,
)
from .currencies import CURRENCIES
from .icons import CATEGORY_ICON_CHOICES, DEFAULT_CATEGORY_ICON

ZERO = Decimal("0.00")
MONEY = {"max_digits": 14, "decimal_places": 4}


def validate_not_in_future(value: date) -> None:
    """Field validator: transactions cannot be dated in the future."""
    if value and value > timezone.localdate():
        raise ValidationError(_("The date cannot be in the future."))


def first_of_month(value: date) -> date:
    return value.replace(day=1)


# ---------------------------------------------------------------------------
# Abstract base classes (inheritance)
# ---------------------------------------------------------------------------
class TimeStampedModel(models.Model):
    """Adds creation / modification timestamps to every subclass."""

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class OwnedQuerySet(models.QuerySet):
    def for_user(self, user):
        return self.filter(owner=user)


class OwnedModel(TimeStampedModel):
    """A record that belongs to exactly one user."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="%(class)s_set",
    )

    objects = OwnedQuerySet.as_manager()

    class Meta:
        abstract = True

    def is_owned_by(self, user) -> bool:
        return self.owner_id == getattr(user, "pk", None)


class SafeDeleteMixin:
    """Turns Django's ``ProtectedError`` into a friendly business-rule error."""

    protected_message = _("This record is still in use and cannot be deleted.")

    def delete_safely(self) -> None:
        try:
            self.delete()
        except ProtectedError as exc:
            raise RecordInUseError(self.protected_message) from exc


# ---------------------------------------------------------------------------
# Accounts (inheritance + polymorphism through proxy models)
# ---------------------------------------------------------------------------
class Account(SafeDeleteMixin, OwnedModel):
    """A place money is kept: a wallet, a bank account or a credit card."""

    class Kind(models.TextChoices):
        CASH = "cash", _("Cash")
        BANK = "bank", _("Bank account")
        CREDIT = "credit", _("Credit card")

    Currency = models.TextChoices(
        "Currency",
        {
            code: (code, f"{code} — {name}")
            for code, name in CURRENCIES
        },
    )

    name = models.CharField(max_length=60)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.CASH)
    currency = models.CharField(max_length=3, choices=Currency.choices, default=Currency.USD)
    # Not editable in forms: the balance only changes through deposit()/withdraw().
    balance = models.DecimalField(**MONEY, default=ZERO, editable=False)
    credit_limit = models.DecimalField(
        **MONEY,
        default=ZERO,
        validators=[MinValueValidator(ZERO)],
        verbose_name=_("Overdraft / credit limit"),
        help_text=_("How far below zero this account may go. Cash accounts must use 0."),
    )

    protected_message = _(
        "This account still has transactions. Delete or move them before deleting the account."
    )

    # Polymorphic class attributes, overridden by the subclasses below.
    icon = "wallet"
    type_label = _("Account")

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "name"], name="unique_account_name_per_user"),
            models.CheckConstraint(
                condition=Q(credit_limit__gte=0), name="account_credit_limit_not_negative"
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def format_money(self, value) -> str:
        return format_currency(value, self.currency)

    # -- Turn a plain Account into its specialised subclass ----------------
    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        if cls is Account and "kind" in instance.__dict__:
            instance.as_typed()
        return instance

    def as_typed(self) -> "Account":
        """Switch this object to the subclass that matches ``kind``.

        Proxy models share one table, so changing ``__class__`` is safe and
        gives the object the right polymorphic behaviour.
        """
        target = ACCOUNT_TYPES.get(self.kind, Account)
        if type(self) is not target:
            self.__class__ = target
        return self

    # -- Polymorphic behaviour (overridden in subclasses) -------------------
    @property
    def available_funds(self) -> Decimal:
        """Money that can still be spent from this account."""
        return self.balance + self.credit_limit

    def limit_description(self) -> str:
        return gettext("No overdraft allowed")

    def insufficient_funds_message(self, amount: Decimal) -> str:
        return gettext(
            "%(account)s only has %(available)s available, so %(amount)s cannot be taken from it."
        ) % {
            "account": self.name,
            "available": self.format_money(self.available_funds),
            "amount": self.format_money(amount),
        }

    # -- Encapsulated balance operations ------------------------------------
    def can_withdraw(self, amount: Decimal) -> bool:
        return has_currency_precision(amount, self.currency) and (
            to_money(amount, self.currency) <= self.available_funds
        )

    def withdraw(self, amount: Decimal) -> None:
        if not has_currency_precision(amount, self.currency):
            raise ValueError(currency_precision_message(self.currency))
        amount = to_money(amount, self.currency)
        if amount <= 0:
            raise ValueError("Withdrawal amount must be positive.")
        if not self.can_withdraw(amount):
            raise InsufficientFundsError(self.insufficient_funds_message(amount), field="amount")
        self.balance = to_money(self.balance - amount, self.currency)

    def deposit(self, amount: Decimal) -> None:
        if not has_currency_precision(amount, self.currency):
            raise ValueError(currency_precision_message(self.currency))
        amount = to_money(amount, self.currency)
        if amount <= 0:
            raise ValueError("Deposit amount must be positive.")
        self.balance = to_money(self.balance + amount, self.currency)

    def apply_change(self, delta: Decimal) -> None:
        """Apply a signed change: negative withdraws, positive deposits."""
        if not has_currency_precision(delta, self.currency):
            raise ValueError(currency_precision_message(self.currency))
        delta = to_money(delta, self.currency)
        if delta < 0:
            self.withdraw(-delta)
        elif delta > 0:
            self.deposit(delta)

    @property
    def is_overdrawn(self) -> bool:
        return self.balance < 0

    def clean(self):
        super().clean()
        if self.currency:
            if not has_currency_precision(self.balance or ZERO, self.currency):
                raise ValidationError({"balance": currency_precision_message(self.currency)})
            if not has_currency_precision(self.credit_limit or ZERO, self.currency):
                raise ValidationError({"credit_limit": currency_precision_message(self.currency)})
        if self.kind == self.Kind.CASH and self.credit_limit and self.credit_limit > 0:
            raise ValidationError({"credit_limit": gettext("Cash accounts cannot have an overdraft or credit limit.")})
        if self.pk and self.balance + (self.credit_limit or ZERO) < 0:
            raise ValidationError(
                {
                    "credit_limit": gettext("The limit must cover the current balance of %(balance)s.")
                    % {"balance": self.format_money(self.balance)}
                }
            )

    def get_absolute_url(self) -> str:
        return reverse("account-detail", args=[self.pk])


class AccountKindManager(models.Manager.from_queryset(OwnedQuerySet)):
    """Manager that only returns accounts of one kind (used by the proxies)."""

    def __init__(self, kind: str):
        super().__init__()
        self.kind = kind

    def get_queryset(self):
        return super().get_queryset().filter(kind=self.kind)


class CashAccount(Account):
    """Physical cash: the balance can never go below zero."""

    KIND = Account.Kind.CASH
    icon = "cash"
    type_label = _("Cash")
    objects = AccountKindManager(KIND)

    class Meta:
        proxy = True

    @property
    def available_funds(self) -> Decimal:
        return self.balance  # cash has no limit at all

    def insufficient_funds_message(self, amount: Decimal) -> str:
        return gettext("Not enough cash in %(account)s: you have %(balance)s.") % {
            "account": self.name,
            "balance": self.format_money(self.balance),
        }

    def save(self, *args, **kwargs):
        self.kind = self.KIND
        self.credit_limit = ZERO
        super().save(*args, **kwargs)


class BankAccount(Account):
    """A bank account that may allow an agreed overdraft."""

    KIND = Account.Kind.BANK
    icon = "bank"
    type_label = _("Bank")
    objects = AccountKindManager(KIND)

    class Meta:
        proxy = True

    def limit_description(self) -> str:
        if self.credit_limit > 0:
            return gettext("Overdraft up to %(amount)s") % {"amount": self.format_money(self.credit_limit)}
        return gettext("No overdraft allowed")

    def insufficient_funds_message(self, amount: Decimal) -> str:
        return gettext(
            "%(account)s would go past its overdraft: only %(available)s is available "
            "(balance plus overdraft)."
        ) % {"account": self.name, "available": self.format_money(self.available_funds)}

    def save(self, *args, **kwargs):
        self.kind = self.KIND
        super().save(*args, **kwargs)


class CreditCardAccount(Account):
    """A credit card: spending creates debt up to the credit limit."""

    KIND = Account.Kind.CREDIT
    icon = "card"
    type_label = _("Credit card")
    objects = AccountKindManager(KIND)

    class Meta:
        proxy = True

    def limit_description(self) -> str:
        return gettext("Credit limit %(amount)s") % {"amount": self.format_money(self.credit_limit)}

    @property
    def amount_owed(self) -> Decimal:
        return max(-self.balance, ZERO)

    @property
    def utilisation(self) -> int:
        """Percentage of the credit limit currently used."""
        if not self.credit_limit:
            return 0
        return min(100, int(self.amount_owed / self.credit_limit * 100))

    def insufficient_funds_message(self, amount: Decimal) -> str:
        return gettext(
            "This would exceed the credit limit of %(account)s: only %(available)s of credit is left."
        ) % {"account": self.name, "available": self.format_money(self.available_funds)}

    def save(self, *args, **kwargs):
        self.kind = self.KIND
        super().save(*args, **kwargs)


ACCOUNT_TYPES: dict[str, type[Account]] = {
    Account.Kind.CASH: CashAccount,
    Account.Kind.BANK: BankAccount,
    Account.Kind.CREDIT: CreditCardAccount,
}


# ---------------------------------------------------------------------------
# Categories and tags
# ---------------------------------------------------------------------------
class CategoryQuerySet(models.QuerySet):
    def available_to(self, user):
        """Default categories plus the user's own categories."""
        return self.filter(Q(owner__isnull=True) | Q(owner=user))

    def expenses(self):
        return self.filter(kind=Category.Kind.EXPENSE)

    def incomes(self):
        return self.filter(kind=Category.Kind.INCOME)


# The default categories created by migration 0002. They are stored in English
# and listed here only so their names are picked up for translation.
DEFAULT_CATEGORY_NAMES = (
    gettext_noop("Groceries"),
    gettext_noop("Rent & Housing"),
    gettext_noop("Transport"),
    gettext_noop("Eating Out"),
    gettext_noop("Utilities"),
    gettext_noop("Health"),
    gettext_noop("Entertainment"),
    gettext_noop("Shopping"),
    gettext_noop("Education"),
    gettext_noop("Other"),
    gettext_noop("Salary"),
    gettext_noop("Freelance"),
    gettext_noop("Gifts"),
    gettext_noop("Other Income"),
)


class Category(SafeDeleteMixin, TimeStampedModel):
    """Groups transactions, e.g. "Groceries" or "Salary".

    Categories without an owner are defaults shared by everyone and can only
    be managed by administrators.
    """

    class Kind(models.TextChoices):
        EXPENSE = "expense", pgettext_lazy("transaction kind", "Expense")
        INCOME = "income", pgettext_lazy("transaction kind", "Income")

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="categories",
        help_text=_("Leave empty for a default category shared by all users."),
    )
    name = models.CharField(max_length=40)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.EXPENSE)
    icon = models.CharField(
        max_length=32,
        choices=CATEGORY_ICON_CHOICES,
        default=DEFAULT_CATEGORY_ICON,
        help_text=_("Choose an icon shown next to the category name."),
    )
    color = models.CharField(
        max_length=7,
        default="#6366F1",
        validators=[RegexValidator(r"^#[0-9a-fA-F]{6}$", _("Use a hex colour such as #6366F1."))],
    )

    objects = CategoryQuerySet.as_manager()

    protected_message = _(
        "This category is used by existing transactions, so it cannot be deleted. "
        "Move those transactions to another category first."
    )

    class Meta:
        ordering = ["kind", "name"]
        verbose_name_plural = _("categories")
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "name", "kind"], name="unique_category_per_owner"
            ),
            models.UniqueConstraint(
                fields=["name", "kind"],
                condition=Q(owner__isnull=True),
                name="unique_default_category",
            ),
        ]

    def __str__(self) -> str:
        return self.display_name

    @property
    def is_default(self) -> bool:
        return self.owner_id is None

    @staticmethod
    def translate_name(name: str, is_default: bool) -> str:
        """Shared default categories are shown in the user's language; own ones as typed."""
        return gettext(name) if is_default and name else name

    @property
    def display_name(self) -> str:
        return self.translate_name(self.name, self.is_default)

    def can_be_managed_by(self, user) -> bool:
        if self.is_default:
            return bool(user.is_staff)
        return self.owner_id == user.pk


class Tag(OwnedModel):
    """A free-form label such as "travel" (many-to-many with transactions)."""

    name = models.CharField(max_length=30)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "name"], name="unique_tag_per_user"),
        ]

    def __str__(self) -> str:
        return self.name


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------
class Transaction(OwnedModel):
    """A single income or expense.

    Always create, change and delete transactions through
    ``tracker.domain.services.TransactionService`` so that account balances
    and budget rules stay consistent.
    """

    Kind = Category.Kind

    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="transactions")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="transactions")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.EXPENSE)
    amount = models.DecimalField(**MONEY, validators=[MinValueValidator(Decimal("0.0001"))])
    original_amount = models.DecimalField(
        **MONEY, null=True, blank=True, validators=[MinValueValidator(Decimal("0.0001"))]
    )
    original_currency = models.CharField(
        max_length=3, choices=Account.Currency.choices, blank=True, default=""
    )
    exchange_rate = models.DecimalField(max_digits=16, decimal_places=8, null=True, blank=True)
    date = models.DateField(default=timezone.localdate, validators=[validate_not_in_future])
    description = models.CharField(max_length=120)
    note = models.TextField(blank=True)
    budget_reason = models.TextField(_("Reason for going over budget"), blank=True)
    tags = models.ManyToManyField(Tag, blank=True, related_name="transactions")

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="transaction_amount_positive"),
        ]
        indexes = [models.Index(fields=["owner", "date"])]

    def __str__(self) -> str:
        return f"{self.description} ({self.account.format_money(self.signed_amount)})"

    @property
    def is_expense(self) -> bool:
        return self.kind == self.Kind.EXPENSE

    @property
    def signed_amount(self) -> Decimal:
        """Negative for expenses, positive for income."""
        amount = self.amount or ZERO
        return -amount if self.is_expense else amount

    @property
    def is_converted(self) -> bool:
        return bool(
            self.original_currency
            and self.original_amount is not None
            and self.account_id
            and self.original_currency != self.account.currency
        )

    @property
    def entered_currency(self) -> str:
        if self.original_currency:
            return self.original_currency
        return self.account.currency if self.account_id else Account.Currency.USD

    @property
    def entered_amount(self) -> Decimal:
        if self.is_converted:
            return self.original_amount
        return self.amount

    @property
    def signed_original_amount(self) -> Decimal | None:
        if self.original_amount is None:
            return None
        return -self.original_amount if self.is_expense else self.original_amount

    def clean(self):
        super().clean()
        if self.account_id and self.amount and not has_currency_precision(
            self.amount, self.account.currency
        ):
            raise ValidationError(
                {"amount": currency_precision_message(self.account.currency)}
            )
        if self.original_currency and self.original_amount is not None and not has_currency_precision(
            self.original_amount, self.original_currency
        ):
            raise ValidationError(
                {"original_amount": currency_precision_message(self.original_currency)}
            )
        if self.category_id and self.category.kind != self.kind:
            raise ValidationError({"category": self.wrong_category_message(self.kind)})

    @classmethod
    def wrong_category_message(cls, kind: str) -> str:
        if kind == cls.Kind.INCOME:
            return gettext("Pick an income category.")
        return gettext("Pick an expense category.")

    def get_absolute_url(self) -> str:
        return reverse("transaction-detail", args=[self.pk])


# ---------------------------------------------------------------------------
# Budgets
# ---------------------------------------------------------------------------
class Budget(OwnedModel):
    """A monthly spending limit for one expense category."""

    class Policy(models.TextChoices):
        STRICT = "strict", _("Strict")
        WARNING = "warning", _("Flexible")
        ROLLOVER = "rollover", _("Rollover")

    WARNING_PERCENT = 80

    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="budgets")
    currency = models.CharField(
        max_length=3, choices=Account.Currency.choices, default=Account.Currency.USD
    )
    month = models.DateField(help_text=_("Stored as the first day of the month."))
    limit = models.DecimalField(**MONEY, validators=[MinValueValidator(Decimal("0.0001"))])
    policy = models.CharField(max_length=10, choices=Policy.choices, default=Policy.WARNING)

    class Meta:
        ordering = ["-month", "category__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "category", "month", "currency"],
                name="unique_budget_per_category_month_currency",
            ),
            models.CheckConstraint(condition=Q(limit__gt=0), name="budget_limit_positive"),
        ]

    def __str__(self) -> str:
        return f"{self.category.name} – {self.month:%B %Y} ({self.currency})"

    def save(self, *args, **kwargs):
        if self.month:
            self.month = first_of_month(self.month)
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if self.month:
            self.month = first_of_month(self.month)
        if self.currency and self.limit and not has_currency_precision(self.limit, self.currency):
            raise ValidationError({"limit": currency_precision_message(self.currency)})
        if self.category_id and self.category.kind != Category.Kind.EXPENSE:
            raise ValidationError({"category": gettext("Budgets can only be set for expense categories.")})

    # -- Encapsulated, read-only calculations --------------------------------
    @cached_property
    def spent(self) -> Decimal:
        total = Transaction.objects.filter(
            owner_id=self.owner_id,
            category_id=self.category_id,
            account__currency=self.currency,
            kind=Transaction.Kind.EXPENSE,
            date__year=self.month.year,
            date__month=self.month.month,
        ).aggregate(total=Sum("amount"))["total"]
        return to_money(total, self.currency)

    def get_policy(self):
        """Return the ``BudgetPolicy`` object that implements this budget's rule."""
        from .domain.policies import policy_for

        return policy_for(self)

    @property
    def allowance(self) -> Decimal:
        """The amount that may be spent this month (rollover adds last month's savings)."""
        return self.get_policy().allowance()

    @property
    def carried_over(self) -> Decimal:
        return to_money(self.allowance - self.limit, self.currency)

    @property
    def remaining(self) -> Decimal:
        return to_money(self.allowance - self.spent, self.currency)

    @property
    def percent_used(self) -> int:
        allowance = self.allowance
        if allowance <= 0:
            return 100
        return int(self.spent / allowance * 100)

    @property
    def status(self) -> str:
        """``ok``, ``warning`` (80 % or more used) or ``over``."""
        if self.spent > self.allowance:
            return "over"
        if self.percent_used >= self.WARNING_PERCENT:
            return "warning"
        return "ok"

    def previous_month_budget(self):
        previous = (self.month.replace(day=1) - timedelta(days=1)).replace(day=1)
        return Budget.objects.filter(
            owner_id=self.owner_id,
            category_id=self.category_id,
            month=previous,
            currency=self.currency,
        ).first()

    def get_absolute_url(self) -> str:
        return reverse("budget-list") + f"?month={self.month:%Y-%m}"


# ---------------------------------------------------------------------------
# User preferences
# ---------------------------------------------------------------------------
class UserPreference(TimeStampedModel):
    """Stores a user's standard dashboard currency for cumulative reporting."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="preference",
    )
    base_currency = models.CharField(
        max_length=3,
        choices=Account.Currency.choices,
        default=Account.Currency.USD,
        verbose_name=_("Standard currency"),
        help_text=_("Dashboard totals and charts are combined and shown in this currency."),
    )
    currency_confirmed = models.BooleanField(default=False)

    def __str__(self) -> str:
        return f"{self.user} ({self.base_currency})"


def get_user_preference(user) -> UserPreference | None:
    if not user or not getattr(user, "is_authenticated", False):
        return None
    try:
        return user.preference
    except UserPreference.DoesNotExist:
        return None


def get_user_base_currency(user) -> str:
    preference = get_user_preference(user)
    return preference.base_currency if preference else Account.Currency.USD


def set_user_base_currency(user, currency: str) -> UserPreference:
    preference, _ = UserPreference.objects.update_or_create(
        user=user,
        defaults={"base_currency": currency, "currency_confirmed": True},
    )
    return preference

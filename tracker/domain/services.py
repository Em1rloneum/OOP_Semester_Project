"""Business operations on transactions (encapsulation).

``TransactionService`` is the only place where transactions are recorded,
changed or deleted. It checks every business rule *before* saving and keeps
account balances in sync, so views stay small and the rules live in one class.

Business rules enforced here:
1. An account cannot be overdrawn beyond what its type allows
   (see the polymorphic ``Account.can_withdraw()``).
2. An expense must respect the budget policy of its category for that month.
3. The category type must match the transaction type (expense vs. income).
4. Users can only use their own accounts and categories (or default ones).
"""

from decimal import Decimal

from django.db import transaction as db_transaction
from django.utils.translation import gettext

from ..models import Account, Budget, Transaction
from .exceptions import BudgetExceededError, BusinessRuleError, OwnershipError
from .exchange import CurrencyConverter, get_converter
from .formatting import (
    currency_precision_message,
    format_currency,
    has_currency_precision,
    to_money,
)


class TransactionService:
    def __init__(self, user, *, converter: CurrencyConverter | None = None):
        self._user = user
        self._converter = converter or get_converter()
        self._warnings: list[str] = []

    @property
    def warnings(self) -> tuple[str, ...]:
        """Non-blocking messages produced by the last operation."""
        return tuple(self._warnings)

    # -- Public API ----------------------------------------------------------
    @db_transaction.atomic
    def record(self, txn: Transaction, tags=None) -> Transaction:
        """Validate and save a new transaction, updating its account balance."""
        self._warnings = []
        txn.owner = self._user
        self._apply_conversion(txn)
        self._validate(txn)
        self._check_budget(txn)

        account = self._locked_account(txn.account_id)
        account.apply_change(txn.signed_amount)
        account.save(update_fields=["balance", "updated_at"])

        txn.save()
        if tags is not None:
            txn.tags.set(tags)
        return txn

    @db_transaction.atomic
    def update(self, txn: Transaction, tags=None) -> Transaction:
        """Save changes to an existing transaction, correcting balances."""
        self._warnings = []
        original = Transaction.objects.select_for_update().select_related("account").get(
            pk=txn.pk, owner=self._user
        )
        txn.owner = self._user
        self._apply_conversion(txn, original=original)
        self._validate(txn)
        self._check_budget(txn, original=original)

        if original.account_id == txn.account_id:
            account = self._locked_account(txn.account_id)
            account.apply_change(txn.signed_amount - original.signed_amount)
            account.save(update_fields=["balance", "updated_at"])
        else:
            old_account = self._locked_account(original.account_id)
            old_account.apply_change(-original.signed_amount)
            old_account.save(update_fields=["balance", "updated_at"])
            new_account = self._locked_account(txn.account_id)
            new_account.apply_change(txn.signed_amount)
            new_account.save(update_fields=["balance", "updated_at"])

        txn.save()
        if tags is not None:
            txn.tags.set(tags)
        return txn

    @db_transaction.atomic
    def delete(self, txn: Transaction) -> None:
        """Delete a transaction and undo its effect on the account."""
        self._warnings = []
        if not txn.is_owned_by(self._user):
            raise OwnershipError(gettext("You can only delete your own transactions."))
        account = self._locked_account(txn.account_id)
        try:
            account.apply_change(-txn.signed_amount)
        except BusinessRuleError as exc:
            raise BusinessRuleError(
                gettext(
                    "Deleting this income would leave %(account)s without enough money "
                    "for the expenses already paid from it. (%(reason)s)"
                )
                % {"account": account.name, "reason": exc.message}
            ) from exc
        account.save(update_fields=["balance", "updated_at"])
        txn.delete()

    # -- Conversion & rule checks ---------------------------------------------
    def _apply_conversion(self, txn: Transaction, original: Transaction | None = None) -> None:
        account_currency = txn.account.currency
        source_currency = (txn.original_currency or "").upper()
        if not source_currency or source_currency == account_currency:
            txn.original_currency = ""
            txn.original_amount = None
            txn.exchange_rate = None
            return

        source_amount = txn.original_amount if txn.original_amount is not None else txn.amount
        if source_amount is None or source_amount <= 0:
            raise BusinessRuleError(gettext("Amount must be greater than zero."), field="amount")
        if not has_currency_precision(source_amount, source_currency):
            raise BusinessRuleError(currency_precision_message(source_currency), field="amount")

        source_amount = to_money(source_amount, source_currency)
        preserve_existing = (
            original is not None
            and original.original_currency == source_currency
            and original.original_amount == source_amount
            and original.account.currency == account_currency
            and original.exchange_rate is not None
            and txn.amount is not None
            and txn.exchange_rate is not None
        )
        if preserve_existing:
            txn.original_currency = source_currency
            txn.original_amount = source_amount
            return

        converted, rate = self._converter.convert_with_rate(
            source_amount, source_currency, account_currency
        )
        if converted <= 0:
            raise BusinessRuleError(
                gettext(
                    "Converted amount in %(currency)s is too small (rounds to %(zero)s). "
                    "Enter a larger amount."
                )
                % {"currency": account_currency, "zero": format_currency(0, account_currency)},
                field="amount",
            )
        txn.original_currency = source_currency
        txn.original_amount = source_amount
        txn.amount = converted
        txn.exchange_rate = rate
    def _validate(self, txn: Transaction) -> None:
        account = txn.account
        category = txn.category
        if account.owner_id != self._user.pk:
            raise OwnershipError(gettext("You can only use your own accounts."), field="account")
        if category.owner_id not in (None, self._user.pk):
            raise OwnershipError(gettext("You can only use your own or default categories."), field="category")
        if category.kind != txn.kind:
            message = (
                gettext("“%(category)s” is an income category; pick an expense category instead.")
                if txn.is_expense
                else gettext("“%(category)s” is an expense category; pick an income category instead.")
            )
            raise BusinessRuleError(
                message % {"category": category.display_name},
                field="category",
            )
        if not has_currency_precision(txn.amount, account.currency):
            raise BusinessRuleError(
                currency_precision_message(account.currency), field="amount"
            )

    def _check_budget(self, txn: Transaction, original: Transaction | None = None) -> None:
        if not txn.is_expense:
            return
        budget = (
            Budget.objects.select_for_update().select_related("category")
            .filter(
                owner=self._user,
                category_id=txn.category_id,
                month=txn.date.replace(day=1),
                currency=txn.account.currency,
            )
            .first()
        )
        if budget is None:
            return

        already_counted = Decimal("0")
        if (
            original is not None
            and original.is_expense
            and original.category_id == txn.category_id
            and original.date.replace(day=1) == budget.month
            and original.account.currency == budget.currency
        ):
            already_counted = original.amount

        decision = budget.get_policy().evaluate(
            txn.amount, already_counted=already_counted, reason=txn.budget_reason
        )
        if not decision.allowed:
            raise BudgetExceededError(decision.message, field="budget_reason")
        if decision.level == "warning":
            self._warnings.append(decision.message)

    def _locked_account(self, account_id) -> Account:
        """Fetch a fresh copy of the account (typed subclass), locked for update."""
        return Account.objects.select_for_update().get(pk=account_id, owner=self._user)

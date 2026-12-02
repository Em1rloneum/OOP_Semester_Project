"""Exceptions raised when a business rule is broken.

Views catch ``BusinessRuleError`` and show its message to the user, so the
application never crashes because of an invalid action.
"""


class BusinessRuleError(Exception):
    """Base class for every rule violation in the domain layer."""

    def __init__(self, message: str, field: str | None = None):
        super().__init__(message)
        self.message = message
        # Optional form field the error belongs to (e.g. "amount").
        self.field = field

    def __str__(self) -> str:
        return self.message


class InsufficientFundsError(BusinessRuleError):
    """An account does not have enough money (or credit) for a withdrawal."""


class BudgetExceededError(BusinessRuleError):
    """A strict budget would be exceeded by an expense."""


class RecordInUseError(BusinessRuleError):
    """A record cannot be deleted because other records depend on it."""


class OwnershipError(BusinessRuleError):
    """A user tried to use a record that belongs to someone else."""

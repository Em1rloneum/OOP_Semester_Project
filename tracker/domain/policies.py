"""Budget policies: abstraction + polymorphism.

``BudgetPolicy`` is an abstract base class. The rest of the application only
calls ``policy.evaluate(amount)`` and never needs to know *which* policy a
budget uses. Each concrete policy decides differently what happens when an
expense would push spending over the limit:

* ``StrictPolicy``   - requires a recorded reason for the expense.
* ``WarningPolicy``  - allows it, but warns the user.
* ``RolloverPolicy`` - like ``WarningPolicy`` (inherits from it), but the
                       allowance also includes money left unspent last month.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal

from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from .formatting import format_currency, to_money

WARNING_RATIO = Decimal("0.80")


@dataclass(frozen=True)
class PolicyDecision:
    """The answer a policy gives about one proposed expense."""

    allowed: bool
    level: str  # "ok", "warning" or "blocked"
    message: str = ""


class BudgetPolicy(ABC):
    """Common interface for every budget rule."""

    code: str = ""
    label: str = ""
    description: str = ""

    def __init__(self, budget):
        self._budget = budget

    @property
    def budget(self):
        return self._budget

    def allowance(self) -> Decimal:
        """How much may be spent this month. Subclasses may extend it."""
        return to_money(self._budget.limit, self._budget.currency)

    def evaluate(
        self, amount: Decimal, already_counted: Decimal = Decimal("0"), *, reason: str = ""
    ) -> PolicyDecision:
        """Check a new expense of ``amount`` against the budget.

        ``already_counted`` is the part of ``amount`` that is already included in
        ``budget.spent`` (used when an existing expense is being edited).

        This is a *template method*: the steps are shared, and only the
        "over the limit" step is delegated to the subclasses.
        """
        allowance = self.allowance()
        currency = self._budget.currency
        new_total = to_money(
            self._budget.spent
            - to_money(already_counted, currency)
            + to_money(amount, currency),
            currency,
        )

        if new_total > allowance:
            return self.on_over_limit(new_total, allowance, reason)

        if allowance > 0 and new_total >= allowance * WARNING_RATIO:
            percent = int(new_total / allowance * 100)
            return PolicyDecision(
                allowed=True,
                level="warning",
                message=gettext(
                    "Heads up: you have now used %(percent)s%% of your %(category)s budget for this month."
                )
                % {"percent": percent, "category": self.category_name},
            )
        return PolicyDecision(allowed=True, level="ok")

    @abstractmethod
    def on_over_limit(self, new_total: Decimal, allowance: Decimal, reason: str) -> PolicyDecision:
        """Decide what happens when spending would exceed the allowance."""

    @property
    def category_name(self) -> str:
        return self._budget.category.display_name


class StrictPolicy(BudgetPolicy):
    code = "strict"
    label = _("Strict")
    description = _("A reason is required for expenses above the limit.")

    def on_over_limit(self, new_total, allowance, reason):
        excess = format_currency(new_total - allowance, self.budget.currency)
        if not reason.strip():
            return PolicyDecision(
                allowed=False,
                level="blocked",
                message=gettext(
                    "This expense puts %(category)s %(excess)s over budget. Add a reason to save it."
                )
                % {"category": self.category_name, "excess": excess},
            )
        return PolicyDecision(
            allowed=True,
            level="warning",
            message=gettext("%(category)s is %(excess)s over budget. Your reason was saved.")
            % {"category": self.category_name, "excess": excess},
        )


class WarningPolicy(BudgetPolicy):
    code = "warning"
    label = _("Flexible")
    description = _("Allows going over the limit, but warns you.")

    def on_over_limit(self, new_total, allowance, reason):
        return PolicyDecision(
            allowed=True,
            level="warning",
            message=gettext("You are now %(excess)s over your %(category)s budget for this month.")
            % {
                "excess": format_currency(new_total - allowance, self.budget.currency),
                "category": self.category_name,
            },
        )


class RolloverPolicy(WarningPolicy):
    code = "rollover"
    label = _("Rollover")
    description = _("Unspent money from last month is added to this month's limit.")

    def allowance(self) -> Decimal:
        base = super().allowance()
        previous = self._budget.previous_month_budget()
        if previous is None:
            return base
        currency = self._budget.currency
        unused = max(to_money(previous.limit, currency) - previous.spent, Decimal("0"))
        return to_money(base + unused, currency)


POLICIES: dict[str, type[BudgetPolicy]] = {
    policy.code: policy for policy in (StrictPolicy, WarningPolicy, RolloverPolicy)
}


def policy_for(budget) -> BudgetPolicy:
    """Factory: create the right policy object for a budget."""
    policy_class = POLICIES.get(budget.policy, WarningPolicy)
    return policy_class(budget)

"""Read-only reports used by the dashboard (encapsulation).

``MonthlySummary`` collects every number the dashboard needs for one user and
one month, and hides the database queries behind simple attributes.
"""

from datetime import date
from decimal import Decimal

from django.db.models import Count, Sum
from django.utils import timezone
from django.utils.functional import cached_property

from ..models import Account, Budget, Transaction
from .formatting import to_money


def shift_month(value: date, months: int) -> date:
    """Return the first day of the month ``months`` away from ``value``."""
    index = value.year * 12 + (value.month - 1) + months
    return date(index // 12, index % 12 + 1, 1)


class MonthlySummary:
    TREND_MONTHS = 6

    def __init__(self, user, month: date | None = None):
        self.user = user
        self.month = (month or timezone.localdate()).replace(day=1)

    # -- Navigation ----------------------------------------------------------
    @property
    def previous_month(self) -> date:
        return shift_month(self.month, -1)

    @property
    def next_month(self) -> date | None:
        candidate = shift_month(self.month, 1)
        return candidate if candidate <= timezone.localdate() else None

    @property
    def is_current_month(self) -> bool:
        return self.month == timezone.localdate().replace(day=1)

    # -- Totals ------------------------------------------------------------------
    @cached_property
    def transaction_count(self) -> int:
        return Transaction.objects.filter(
            owner=self.user, date__year=self.month.year, date__month=self.month.month
        ).count()

    @cached_property
    def currency_summaries(self) -> list[dict]:
        """Return independent dashboard totals and charts for each account currency."""
        currencies = (
            Account.objects.filter(owner=self.user)
            .values_list("currency", flat=True)
            .distinct()
            .order_by("currency")
        )
        return [self._currency_summary(currency) for currency in currencies]

    def _single_currency_summary(self) -> dict:
        summaries = self.currency_summaries
        if len(summaries) > 1:
            raise ValueError("Use currency_summaries when accounts use multiple currencies.")
        return summaries[0] if summaries else self._currency_summary(Account.Currency.USD)

    @property
    def total_income(self) -> Decimal:
        return self._single_currency_summary()["total_income"]

    @property
    def total_expenses(self) -> Decimal:
        return self._single_currency_summary()["total_expenses"]

    @property
    def net(self) -> Decimal:
        return self._single_currency_summary()["net"]

    @property
    def savings_rate(self) -> int:
        return self._single_currency_summary()["savings_rate"]

    @property
    def spending_by_category(self) -> list[dict]:
        return self._single_currency_summary()["spending_by_category"]

    @property
    def donut_gradient(self) -> str:
        return self._single_currency_summary()["donut_gradient"]

    @property
    def trend(self) -> list[dict]:
        return self._single_currency_summary()["trend"]

    def _currency_summary(self, currency: str) -> dict:
        transactions = Transaction.objects.filter(
            owner=self.user,
            account__currency=currency,
            date__year=self.month.year,
            date__month=self.month.month,
        )
        income = to_money(
            transactions.filter(kind=Transaction.Kind.INCOME).aggregate(total=Sum("amount"))["total"],
            currency,
        )
        expenses = to_money(
            transactions.filter(kind=Transaction.Kind.EXPENSE).aggregate(total=Sum("amount"))["total"],
            currency,
        )
        net = to_money(income - expenses, currency)

        rows = (
            transactions.filter(kind=Transaction.Kind.EXPENSE)
            .values("category__id", "category__name", "category__icon", "category__color")
            .annotate(total=Sum("amount"), count=Count("id"))
            .order_by("-total")
        )
        denominator = expenses or Decimal("1")
        spending_by_category = [
            {
                "id": row["category__id"],
                "name": row["category__name"],
                "icon": row["category__icon"],
                "color": row["category__color"],
                "total": to_money(row["total"], currency),
                "count": row["count"],
                "percent": round(float(row["total"] / denominator * 100), 1),
            }
            for row in rows
        ]

        if spending_by_category:
            stops, start = [], 0.0
            for row in spending_by_category:
                end = start + row["percent"]
                stops.append(f"{row['color']} {start:.1f}% {end:.1f}%")
                start = end
            donut_gradient = f"conic-gradient({', '.join(stops)})"
        else:
            donut_gradient = "conic-gradient(var(--surface-2) 0 100%)"

        months = [shift_month(self.month, -offset) for offset in range(self.TREND_MONTHS - 1, -1, -1)]
        first = months[0]
        trend_rows = (
            Transaction.objects.filter(
                owner=self.user,
                account__currency=currency,
                date__gte=first,
                date__lt=shift_month(self.month, 1),
            )
            .values("date__year", "date__month", "kind")
            .annotate(total=Sum("amount"))
        )
        totals = {
            (row["date__year"], row["date__month"], row["kind"]): row["total"]
            for row in trend_rows
        }
        trend = []
        for month in months:
            trend.append(
                {
                    "month": month,
                    "income": to_money(
                        totals.get((month.year, month.month, Transaction.Kind.INCOME)), currency
                    ),
                    "expense": to_money(
                        totals.get((month.year, month.month, Transaction.Kind.EXPENSE)), currency
                    ),
                }
            )
        peak = max([max(item["income"], item["expense"]) for item in trend] + [Decimal("1")])
        for item in trend:
            item["income_pct"] = int(item["income"] / peak * 100)
            item["expense_pct"] = int(item["expense"] / peak * 100)

        return {
            "currency": currency,
            "total_income": income,
            "total_expenses": expenses,
            "net": net,
            "savings_rate": max(0, int(net / income * 100)) if income > 0 else 0,
            "spending_by_category": spending_by_category,
            "donut_gradient": donut_gradient,
            "trend": trend,
        }

    # -- Budgets, recent activity, trend --------------------------------------
    @cached_property
    def budgets(self) -> list[Budget]:
        return list(
            Budget.objects.filter(owner=self.user, month=self.month).select_related("category")
        )

    @cached_property
    def budgets_over_limit(self) -> int:
        return sum(1 for budget in self.budgets if budget.status == "over")

    @cached_property
    def recent_transactions(self):
        return list(
            Transaction.objects.filter(
                owner=self.user, date__year=self.month.year, date__month=self.month.month
            )
            .select_related("category", "account")
            .order_by("-date", "-id")[:6]
        )


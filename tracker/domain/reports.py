"""Read-only reports used by the dashboard (encapsulation).

``MonthlySummary`` collects every number the dashboard needs for one user and
one month, automatically converting multi-currency transactions into the user's
standard display currency so the dashboard presents one cumulative total.
"""

from datetime import date
from decimal import Decimal
import math

from django.db.models import Count, Sum
from django.utils import timezone
from django.utils.functional import cached_property

from ..models import Budget, Category, Transaction, get_user_base_currency
from .exchange import CurrencyConverter, get_converter
from .formatting import to_money


def _compact_tick(value: float) -> str:
    """Format a Y-axis scale tick compactly (e.g. ``0``, ``500``, ``1.5k``, ``4k``)."""
    if value <= 0:
        return "0"
    for divisor, suffix in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "k")):
        if value >= divisor:
            scaled = value / divisor
            return f"{scaled:.0f}{suffix}" if abs(scaled - round(scaled)) < 0.05 else f"{scaled:.1f}{suffix}"
    return f"{value:.0f}" if abs(value - round(value)) < 0.05 else f"{value:.1f}"


def _nice_scale(raw_peak: Decimal) -> tuple[Decimal, list[str]]:
    """Compute a clean 4-step ceiling and 5 Y-axis tick labels (top to 0)."""
    peak_f = float(raw_peak)
    if peak_f <= 0:
        return Decimal("1"), ["100", "75", "50", "25", "0"]
    raw_step = peak_f / 4.0
    magnitude = 10 ** math.floor(math.log10(raw_step))
    step = magnitude
    for mult in (1.0, 2.0, 2.5, 5.0, 10.0):
        candidate = mult * magnitude
        if candidate >= raw_step:
            step = candidate
            break
    ticks = [_compact_tick(step * i) for i in range(4, -1, -1)]
    return Decimal(str(step * 4)), ticks


def shift_month(value: date, months: int) -> date:
    """Return the first day of the month ``months`` away from ``value``."""
    index = value.year * 12 + (value.month - 1) + months
    return date(index // 12, index % 12 + 1, 1)


class MonthlySummary:
    TREND_MONTHS = 6

    def __init__(
        self,
        user,
        month: date | None = None,
        *,
        display_currency: str | None = None,
        converter: CurrencyConverter | None = None,
    ):
        self.user = user
        self.month = (month or timezone.localdate()).replace(day=1)
        self.display_currency = (display_currency or get_user_base_currency(user)).upper()
        self.converter = converter or get_converter()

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
    def overview(self) -> dict:
        """Cumulative totals, category breakdown, and trend in ``display_currency``."""
        target = self.display_currency
        transactions = Transaction.objects.filter(
            owner=self.user,
            date__year=self.month.year,
            date__month=self.month.month,
        )

        # 1. Cumulative income and expenses across all currencies
        totals_by_currency_kind = (
            transactions.values("account__currency", "kind")
            .annotate(total=Sum("amount"))
            .order_by()
        )
        exact_income = Decimal("0")
        exact_expenses = Decimal("0")
        source_currencies: set[str] = set()
        for row in totals_by_currency_kind:
            src_currency = row["account__currency"]
            source_currencies.add(src_currency)
            converted = self.converter.convert_exact(row["total"], src_currency, target)
            if row["kind"] == Transaction.Kind.INCOME:
                exact_income += converted
            else:
                exact_expenses += converted

        # Also note any original foreign currencies entered directly on transactions.
        orig_currencies = (
            transactions.exclude(original_currency="")
            .values_list("original_currency", flat=True)
            .distinct()
        )
        source_currencies.update(orig_currencies)

        income = to_money(exact_income, target)
        expenses = to_money(exact_expenses, target)
        net = to_money(income - expenses, target)

        # 2. Cumulative spending by category across all currencies
        cat_rows = (
            transactions.filter(kind=Transaction.Kind.EXPENSE)
            .values(
                "category__id",
                "category__name",
                "category__owner_id",
                "category__icon",
                "category__color",
                "account__currency",
            )
            .annotate(total=Sum("amount"), count=Count("id"))
            .order_by()
        )
        by_category: dict[int, dict] = {}
        for row in cat_rows:
            cid = row["category__id"]
            entry = by_category.setdefault(
                cid,
                {
                    "id": cid,
                    "name": Category.translate_name(row["category__name"], row["category__owner_id"] is None),
                    "icon": row["category__icon"],
                    "color": row["category__color"],
                    "exact_total": Decimal("0"),
                    "count": 0,
                },
            )
            entry["exact_total"] += self.converter.convert_exact(
                row["total"], row["account__currency"], target
            )
            entry["count"] += row["count"]

        denominator = expenses or Decimal("1")
        spending_by_category = []
        for entry in by_category.values():
            cat_total = to_money(entry["exact_total"], target)
            spending_by_category.append(
                {
                    "id": entry["id"],
                    "name": entry["name"],
                    "icon": entry["icon"],
                    "color": entry["color"],
                    "total": cat_total,
                    "count": entry["count"],
                    "percent": round(float(cat_total / denominator * 100), 1),
                }
            )
        spending_by_category.sort(key=lambda item: (-item["total"], item["name"]))

        if spending_by_category:
            stops, start = [], 0.0
            for row in spending_by_category:
                end = start + row["percent"]
                stops.append(f"{row['color']} {start:.1f}% {end:.1f}%")
                start = end
            donut_gradient = f"conic-gradient({', '.join(stops)})"
        else:
            donut_gradient = "conic-gradient(var(--surface-2) 0 100%)"

        # 3. Cumulative 6-month trend across all currencies
        months = [shift_month(self.month, -offset) for offset in range(self.TREND_MONTHS - 1, -1, -1)]
        first = months[0]
        trend_rows = (
            Transaction.objects.filter(
                owner=self.user,
                date__gte=first,
                date__lt=shift_month(self.month, 1),
            )
            .values("date__year", "date__month", "account__currency", "kind")
            .annotate(total=Sum("amount"))
            .order_by()
        )
        trend_totals: dict[tuple[int, int, str], Decimal] = {}
        for row in trend_rows:
            key = (row["date__year"], row["date__month"], row["kind"])
            trend_totals[key] = trend_totals.get(key, Decimal("0")) + self.converter.convert_exact(
                row["total"], row["account__currency"], target
            )

        trend = []
        for month in months:
            m_income = to_money(
                trend_totals.get((month.year, month.month, Transaction.Kind.INCOME)),
                target,
            )
            m_expense = to_money(
                trend_totals.get((month.year, month.month, Transaction.Kind.EXPENSE)),
                target,
            )
            trend.append(
                {
                    "month": month,
                    "income": m_income,
                    "expense": m_expense,
                    "net": to_money(m_income - m_expense, target),
                }
            )
        raw_peak = max([max(item["income"], item["expense"]) for item in trend] + [Decimal("0")])
        scale_max, trend_ticks = _nice_scale(raw_peak)
        for item in trend:
            item["income_pct"] = min(100, int(round(float(item["income"] / scale_max) * 100))) if raw_peak > 0 else 0
            item["expense_pct"] = min(100, int(round(float(item["expense"] / scale_max) * 100))) if raw_peak > 0 else 0

        return {
            "currency": target,
            "total_income": income,
            "total_expenses": expenses,
            "net": net,
            "savings_rate": max(0, int(net / income * 100)) if income > 0 else 0,
            "spending_by_category": spending_by_category,
            "donut_gradient": donut_gradient,
            "trend": trend,
            "trend_ticks": trend_ticks,
            "source_currencies": sorted(source_currencies),
            "converted_from_currencies": sorted(c for c in source_currencies if c != target),
        }

    @property
    def currency_summaries(self) -> list[dict]:
        """Single cumulative overview in ``display_currency``."""
        return [self.overview]

    @property
    def total_income(self) -> Decimal:
        return self.overview["total_income"]

    @property
    def total_expenses(self) -> Decimal:
        return self.overview["total_expenses"]

    @property
    def net(self) -> Decimal:
        return self.overview["net"]

    @property
    def savings_rate(self) -> int:
        return self.overview["savings_rate"]

    @property
    def spending_by_category(self) -> list[dict]:
        return self.overview["spending_by_category"]

    @property
    def donut_gradient(self) -> str:
        return self.overview["donut_gradient"]

    @property
    def trend(self) -> list[dict]:
        return self.overview["trend"]

    @property
    def converted_from_currencies(self) -> list[str]:
        return self.overview["converted_from_currencies"]

    # -- Budgets & recent activity --------------------------------------------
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

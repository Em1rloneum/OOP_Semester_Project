"""Search, filtering and sorting of transactions (encapsulated in one class)."""

from decimal import Decimal

from django.db.models import Q, Sum

from .domain.exchange import get_converter
from .domain.formatting import to_money
from .forms import TransactionFilterForm
from .models import Transaction, get_user_base_currency


class TransactionFilter:
    """Turns the GET parameters of the list page into a filtered queryset."""

    FILTER_FIELDS = (
        "q",
        "kind",
        "currency",
        "category",
        "account",
        "date_from",
        "date_to",
        "min_amount",
        "max_amount",
    )

    def __init__(self, user, data=None):
        self.user = user
        self.form = TransactionFilterForm(data or None, user=user)
        self._queryset = None

    @property
    def is_active(self) -> bool:
        """True when at least one filter (not just sorting) is applied."""
        if not self.form.is_bound or not self.form.is_valid():
            return False
        return any(self.form.cleaned_data.get(name) not in (None, "") for name in self.FILTER_FIELDS)

    @property
    def queryset(self):
        if self._queryset is None:
            self._queryset = self._build()
        return self._queryset

    def totals(self) -> list[dict]:
        # Re-select by primary key so the tag join used by search cannot double-count.
        matching = Transaction.objects.filter(pk__in=self.queryset.order_by().values("pk"))
        rows = matching.values("account__currency", "kind").annotate(total=Sum("amount")).order_by()
        if not rows:
            return []

        selected_currency = (
            self.form.cleaned_data.get("currency")
            if self.form.is_bound and self.form.is_valid()
            else ""
        )
        target_currency = selected_currency or get_user_base_currency(self.user)
        converter = get_converter()

        exact_income = Decimal("0")
        exact_expense = Decimal("0")
        source_currencies: set[str] = set()
        for row in rows:
            src_currency = row["account__currency"]
            source_currencies.add(src_currency)
            converted = converter.convert_exact(row["total"], src_currency, target_currency)
            if row["kind"] == Transaction.Kind.INCOME:
                exact_income += converted
            else:
                exact_expense += converted

        income = to_money(exact_income, target_currency)
        expense = to_money(exact_expense, target_currency)
        return [
            {
                "currency": target_currency,
                "income": income,
                "expense": expense,
                "net": to_money(income - expense, target_currency),
                "converted_from": sorted(c for c in source_currencies if c != target_currency),
            }
        ]

    def _build(self):
        qs = (
            Transaction.objects.filter(owner=self.user)
            .select_related("category", "account")
            .prefetch_related("tags")
        )
        if not self.form.is_bound:
            return qs.order_by("-date", "-id")
        if not self.form.is_valid():
            # Invalid filters: show everything and let the form display its errors.
            return qs.order_by("-date", "-id")

        data = self.form.cleaned_data
        if data["q"]:
            term = data["q"].strip()
            qs = qs.filter(
                Q(description__icontains=term) | Q(note__icontains=term) | Q(tags__name__icontains=term)
            ).distinct()
        if data["kind"]:
            qs = qs.filter(kind=data["kind"])
        if data["currency"]:
            qs = qs.filter(account__currency=data["currency"])
        if data["category"]:
            qs = qs.filter(category=data["category"])
        if data["account"]:
            qs = qs.filter(account=data["account"])
        if data["date_from"]:
            qs = qs.filter(date__gte=data["date_from"])
        if data["date_to"]:
            qs = qs.filter(date__lte=data["date_to"])
        if data["min_amount"] is not None:
            qs = qs.filter(amount__gte=data["min_amount"])
        if data["max_amount"] is not None:
            qs = qs.filter(amount__lte=data["max_amount"])

        sort = data["sort"] or "-date"
        return qs.order_by(sort, "-id")

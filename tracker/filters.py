"""Search, filtering and sorting of transactions (encapsulated in one class)."""

from django.db.models import Q, Sum

from .domain.formatting import to_money
from .forms import TransactionFilterForm
from .models import Transaction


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

    def totals(self) -> dict:
        # Re-select by primary key so the tag join used by search cannot double-count.
        matching = Transaction.objects.filter(pk__in=self.queryset.order_by().values("pk"))
        rows = matching.values("account__currency", "kind").annotate(total=Sum("amount")).order_by()
        totals = {}
        for row in rows:
            currency = row["account__currency"]
            totals.setdefault(
                currency,
                {
                    "currency": currency,
                    "income": to_money(0, currency),
                    "expense": to_money(0, currency),
                },
            )
            totals[currency][row["kind"]] = to_money(row["total"], currency)
        return [
            {**values, "net": values["income"] - values["expense"]}
            for values in sorted(totals.values(), key=lambda item: item["currency"])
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

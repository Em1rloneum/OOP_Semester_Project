from datetime import date
from decimal import Decimal

from django import forms
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from .icons import CATEGORY_ICON_CHOICES, DEFAULT_CATEGORY_ICON, resolve_icon_name
from .models import (
    ZERO,
    Account,
    Budget,
    Category,
    Tag,
    Transaction,
    get_user_base_currency,
)
from .domain.exceptions import BusinessRuleError
from .domain.exchange import get_converter
from .domain.formatting import (
    currency_decimal_places,
    currency_precision_message,
    format_currency,
    has_currency_precision,
    to_money,
)


class StyledFormMixin:
    """Adds the project's CSS classes to every widget (keeps templates simple)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.RadioSelect, forms.CheckboxSelectMultiple)):
                continue
            if isinstance(widget, forms.CheckboxInput):
                css = "checkbox"
            elif isinstance(widget, forms.Select):
                css = "input select"
            else:
                css = "input"
            widget.attrs["class"] = f"{css} {widget.attrs.get('class', '')}".strip()


class SearchableSelect(forms.Select):
    def __init__(self, *args, **kwargs):
        attrs = kwargs.get("attrs") or {}
        attrs["data-searchable-select"] = "true"
        kwargs["attrs"] = attrs
        super().__init__(*args, **kwargs)

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        if value:
            option["attrs"]["data-decimal-places"] = currency_decimal_places(str(value))
        return option


class AccountSelect(forms.Select):
    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        account = getattr(value, "instance", None)
        if account is not None:
            option["attrs"]["data-decimal-places"] = currency_decimal_places(account.currency)
            option["attrs"]["data-currency"] = account.currency
            option["attrs"]["data-account-name"] = account.name
        return option


class UserFormMixin:
    """Forms that need to know the current user receive it as ``user=``."""

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------
class AccountForm(UserFormMixin, StyledFormMixin, forms.ModelForm):
    opening_balance = forms.DecimalField(
        max_digits=14,
        decimal_places=4,
        initial=ZERO,
        label=_("Opening balance"),
        help_text=_("In the selected currency. Use a negative number for credit card debt."),
    )

    class Meta:
        model = Account
        fields = ["name", "kind", "currency", "credit_limit"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": _("e.g. Main bank account")}),
            "currency": SearchableSelect,
        }
        labels = {
            "name": pgettext_lazy("object name", "Name"),
            "kind": _("Kind"),
            "currency": _("Currency"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._original_kind = self.instance.kind
        default_currency = self.instance.currency if self.instance.pk else get_user_base_currency(self.user)
        self.fields["currency"].required = False
        self.fields["currency"].initial = default_currency
        self.fields["credit_limit"].help_text = _("In the selected currency. Cash accounts must use 0.")
        self._set_amount_precision(default_currency)
        if self.instance.pk:
            # The balance is changed by transactions only (encapsulation).
            del self.fields["opening_balance"]

    def _set_amount_precision(self, currency):
        places = currency_decimal_places(currency)
        step = "1" if places == 0 else f"0.{'0' * (places - 1)}1"
        for name in ("opening_balance", "credit_limit"):
            field = self.fields.get(name)
            if field:
                field.widget.attrs["step"] = step
                field.widget.attrs["placeholder"] = f"0.{('0' * places)}" if places else "0"

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        duplicates = Account.objects.filter(owner=self.user, name__iexact=name).exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError(gettext("You already have an account with this name."))
        return name

    def clean_currency(self):
        return self.cleaned_data.get("currency") or (
            self.instance.currency if self.instance.pk else get_user_base_currency(self.user)
        )

    def clean(self):
        cleaned = super().clean()
        kind = cleaned.get("kind")
        limit = cleaned.get("credit_limit") or ZERO
        if kind == Account.Kind.CASH and limit > 0:
            self.add_error("credit_limit", gettext("Cash accounts cannot have an overdraft or credit limit."))
            return cleaned
        balance = cleaned.get("opening_balance") if not self.instance.pk else self.instance.balance
        currency = cleaned.get("currency")
        for field_name in ("opening_balance", "credit_limit"):
            value = cleaned.get(field_name)
            if value is not None and currency and not has_currency_precision(value, currency):
                self.add_error(field_name, currency_precision_message(currency))
        if balance is not None and balance + limit < 0:
            self.add_error(
                "credit_limit" if self.instance.pk else "opening_balance",
                gettext("The balance cannot be lower than the overdraft / credit limit allows."),
            )
        if (
            self.instance.pk
            and currency != self.instance.currency
            and self.instance.transactions.exists()
        ):
            self.add_error("currency", gettext("The currency cannot change after transactions have been recorded."))
        return cleaned

    def save(self, commit=True):
        account = super().save(commit=False)
        account.owner = self.user
        if account.pk and account.kind != self._original_kind:
            account.__class__ = Account
        if not account.pk:
            account.balance = self.cleaned_data.get("opening_balance") or ZERO
        if commit:
            account.save()
        return account


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------
class CategoryForm(UserFormMixin, StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "kind", "icon", "color"]
        widgets = {
            "color": forms.TextInput(attrs={"type": "color", "class": "color-input"}),
            "icon": forms.RadioSelect,
        }
        labels = {
            "name": pgettext_lazy("object name", "Name"),
            "kind": _("Kind"),
            "icon": _("Icon"),
            "color": _("Color"),
        }

    def __init__(self, *args, default=False, **kwargs):
        # ``default=True`` is used by administrators editing shared categories.
        self.is_default = default
        super().__init__(*args, **kwargs)
        self.fields["icon"].choices = CATEGORY_ICON_CHOICES
        if self.instance.pk:
            self.initial["icon"] = resolve_icon_name(self.instance.icon, default=DEFAULT_CATEGORY_ICON)
        elif not self.initial.get("icon"):
            self.initial["icon"] = DEFAULT_CATEGORY_ICON

    def clean(self):
        cleaned = super().clean()
        name, kind = cleaned.get("name"), cleaned.get("kind")
        if name and kind:
            owner = None if self.is_default else self.user
            clash = Category.objects.filter(owner=owner, name__iexact=name.strip(), kind=kind)
            if clash.exclude(pk=self.instance.pk).exists():
                self.add_error("name", gettext("A category with this name and type already exists."))
        if self.instance.pk and kind and kind != self.instance.kind and self.instance.transactions.exists():
            self.add_error("kind", gettext("The type cannot change while transactions use this category."))
        return cleaned

    def save(self, commit=True):
        category = super().save(commit=False)
        category.owner = None if self.is_default else self.user
        category.name = category.name.strip()
        if commit:
            category.save()
        return category


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------
class CategorySelect(forms.Select):
    """A <select> whose options carry ``data-kind`` so JavaScript can filter them."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        instance = getattr(value, "instance", None)
        if instance is not None:
            option["attrs"]["data-kind"] = instance.kind
        return option


class AccountChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.name} ({obj.currency})"


class TransactionForm(UserFormMixin, StyledFormMixin, forms.ModelForm):
    currency = forms.ChoiceField(
        choices=Account.Currency.choices,
        required=False,
        label=_("Currency"),
        widget=SearchableSelect,
        help_text=_("Pick any currency. If it differs from the account currency, it converts automatically."),
    )
    tags_text = forms.CharField(
        label=_("Tags"),
        required=False,
        help_text=_("Optional, separated by commas – e.g. travel, work"),
        widget=forms.TextInput(attrs={"placeholder": _("travel, work")}),
    )

    class Meta:
        model = Transaction
        fields = ["kind", "amount", "date", "description", "account", "category", "note", "budget_reason"]
        widgets = {
            "kind": forms.RadioSelect(attrs={"class": "segmented-input"}),
            "amount": forms.NumberInput(attrs={"step": "0.01", "min": "0.01", "placeholder": "0.00"}),
            "date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "description": forms.TextInput(attrs={"placeholder": _("e.g. Weekly groceries")}),
            "category": CategorySelect,
            "budget_reason": forms.Textarea(attrs={"rows": 2}),
            "note": forms.Textarea(attrs={"rows": 3, "placeholder": _("Anything worth remembering…")}),
        }
        labels = {
            "kind": _("Kind"),
            "amount": _("Amount"),
            "date": _("Date"),
            "description": _("Description"),
            "account": _("Account"),
            "category": _("Category"),
            "note": _("Note"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._conversion: tuple[Decimal, str, Decimal, Decimal] | None = None
        self.fields["amount"].help_text = _("Converted automatically when the transaction currency differs from the account.")
        self.fields["kind"].choices = Transaction.Kind.choices
        self.fields["account"] = AccountChoiceField(
            queryset=Account.objects.filter(owner=self.user),
            # Replaced after StyledFormMixin ran, so it needs the CSS class itself.
            widget=AccountSelect(attrs={"class": "input select"}),
            label=_("Account"),
        )
        self.fields["account"].empty_label = _("Choose an account")
        self.fields["category"].queryset = Category.objects.available_to(self.user)
        self.fields["category"].empty_label = _("Choose a category")
        self.fields["date"].widget.attrs["max"] = timezone.localdate().isoformat()
        if self.instance.pk:
            self.fields["tags_text"].initial = ", ".join(t.name for t in self.instance.tags.all())
            self.fields["currency"].initial = self.instance.entered_currency
            if self.instance.is_converted:
                self.initial["amount"] = self.instance.original_amount
        else:
            initial_account = self.initial.get("account")
            if isinstance(initial_account, Account):
                default_currency = initial_account.currency
            else:
                default_currency = get_user_base_currency(self.user)
            self.fields["currency"].initial = default_currency
        active_currency = self["currency"].value() or get_user_base_currency(self.user)
        self._set_amount_precision(active_currency)

    def _set_amount_precision(self, currency):
        places = currency_decimal_places(currency)
        step = "1" if places == 0 else f"0.{'0' * (places - 1)}1"
        self.fields["amount"].widget.attrs.update(
            step=step,
            min=step,
            placeholder=f"0.{('0' * places)}" if places else "0",
        )

    def clean_description(self):
        return self.cleaned_data["description"].strip()

    def clean_tags_text(self):
        raw = self.cleaned_data.get("tags_text", "")
        names = []
        for part in raw.split(","):
            name = part.strip().lower()
            if not name:
                continue
            if len(name) > 30:
                raise forms.ValidationError(gettext("Each tag can be at most 30 characters long."))
            if name not in names:
                names.append(name)
        if len(names) > 8:
            raise forms.ValidationError(gettext("Use at most 8 tags."))
        return names

    def clean(self):
        cleaned = super().clean()
        kind, category = cleaned.get("kind"), cleaned.get("category")
        if kind and category and category.kind != kind:
            message = (
                gettext("Pick an income category for this transaction.")
                if kind == Transaction.Kind.INCOME
                else gettext("Pick an expense category for this transaction.")
            )
            self.add_error("category", message)
        account, amount = cleaned.get("account"), cleaned.get("amount")
        entered_currency = cleaned.get("currency") or (
            account.currency if account else get_user_base_currency(self.user)
        )
        cleaned["currency"] = entered_currency
        self._conversion = None

        if account and amount is not None:
            if not has_currency_precision(amount, entered_currency):
                self.add_error("amount", currency_precision_message(entered_currency))
                return cleaned
            if entered_currency != account.currency:
                source_amount = to_money(amount, entered_currency)
                preserve_existing = (
                    self.instance.pk
                    and self.instance.original_currency == entered_currency
                    and self.instance.original_amount == source_amount
                    and self.instance.account_id
                    and self.instance.account.currency == account.currency
                    and self.instance.exchange_rate is not None
                )
                if preserve_existing:
                    converted = self.instance.amount
                    rate = self.instance.exchange_rate
                else:
                    try:
                        converted, rate = get_converter().convert_with_rate(
                            source_amount, entered_currency, account.currency
                        )
                    except BusinessRuleError as exc:
                        self.add_error("currency", exc.message)
                        return cleaned
                if converted <= 0:
                    self.add_error(
                        "amount",
                        gettext(
                            "Converted amount in %(currency)s is too small (rounds to %(zero)s). "
                            "Enter a larger amount."
                        )
                        % {"currency": account.currency, "zero": format_currency(0, account.currency)},
                    )
                    return cleaned
                self._conversion = (source_amount, entered_currency, converted, rate)
                cleaned["amount"] = converted
        return cleaned

    def _post_clean(self):
        if self._conversion is not None:
            source_amount, entered_currency, converted, rate = self._conversion
            self.instance.original_amount = source_amount
            self.instance.original_currency = entered_currency
            self.instance.exchange_rate = rate
            self.instance.amount = converted
        else:
            self.instance.original_amount = None
            self.instance.original_currency = ""
            self.instance.exchange_rate = None
        super()._post_clean()

    def save(self, commit=True):
        txn = super().save(commit=False)
        if self._conversion is not None:
            source_amount, entered_currency, converted, rate = self._conversion
            txn.original_amount = source_amount
            txn.original_currency = entered_currency
            txn.amount = converted
            txn.exchange_rate = rate
        else:
            txn.original_amount = None
            txn.original_currency = ""
            txn.exchange_rate = None
        if commit:
            txn.save()
        return txn

    def tag_objects(self) -> list[Tag]:
        return [
            Tag.objects.get_or_create(owner=self.user, name=name)[0]
            for name in self.cleaned_data.get("tags_text", [])
        ]


class BaseCurrencyForm(StyledFormMixin, forms.Form):
    """Select the user's standard dashboard display currency."""

    base_currency = forms.ChoiceField(
        choices=Account.Currency.choices,
        label=_("Standard currency"),
        widget=SearchableSelect,
        help_text=_("Dashboard totals and charts are combined and shown in this currency."),
    )


# ---------------------------------------------------------------------------
# Budgets
# ---------------------------------------------------------------------------
class MonthField(forms.DateField):
    """Accepts ``YYYY-MM`` from an <input type="month"> and returns the 1st of that month."""

    widget = forms.DateInput(attrs={"type": "month"}, format="%Y-%m")
    input_formats = ["%Y-%m", "%Y-%m-%d"]

    def to_python(self, value):
        result = super().to_python(value)
        return result.replace(day=1) if result else result


class BudgetForm(UserFormMixin, StyledFormMixin, forms.ModelForm):
    month = MonthField(label=_("Month"))

    class Meta:
        model = Budget
        fields = ["category", "currency", "month", "limit", "policy"]
        widgets = {
            "currency": SearchableSelect,
            "limit": forms.NumberInput(attrs={"step": "0.01", "min": "0.01", "placeholder": "0.00"}),
            "policy": forms.RadioSelect,
        }
        labels = {
            "category": _("Category"),
            "currency": _("Currency"),
            "limit": _("Monthly limit"),
            "policy": _("Budget policy"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.available_to(self.user).expenses()
        self.fields["category"].empty_label = _("Choose an expense category")
        self.fields["currency"].required = False
        self.fields["currency"].initial = self.instance.currency or Account.Currency.USD
        self.fields["currency"].help_text = _("Only expenses in this currency count toward the limit.")
        self._set_limit_precision(self["currency"].value() or Account.Currency.USD)

    def _set_limit_precision(self, currency):
        places = currency_decimal_places(currency)
        step = "1" if places == 0 else f"0.{'0' * (places - 1)}1"
        self.fields["limit"].widget.attrs.update(
            step=step,
            min=step,
            placeholder=f"0.{('0' * places)}" if places else "0",
        )

    def clean_currency(self):
        return self.cleaned_data.get("currency") or (
            self.instance.currency if self.instance.pk else get_user_base_currency(self.user)
        )

    def clean(self):
        cleaned = super().clean()
        category, month, currency = (
            cleaned.get("category"),
            cleaned.get("month"),
            cleaned.get("currency"),
        )
        limit = cleaned.get("limit")
        if currency and limit is not None and not has_currency_precision(limit, currency):
            self.add_error("limit", currency_precision_message(currency))
        if category and month and currency:
            clash = Budget.objects.filter(
                owner=self.user, category=category, month=month, currency=currency
            )
            if clash.exclude(pk=self.instance.pk).exists():
                self.add_error(
                    "category",
                    gettext("You already have a %(category)s budget in %(currency)s for %(month)s.")
                    % {
                        "category": category.display_name,
                        "currency": currency,
                        "month": date_format(month, "YEAR_MONTH_FORMAT"),
                    },
                )
        return cleaned

    def save(self, commit=True):
        budget = super().save(commit=False)
        budget.owner = self.user
        if commit:
            budget.save()
        return budget


# ---------------------------------------------------------------------------
# Search / filter form
# ---------------------------------------------------------------------------
class TransactionFilterForm(UserFormMixin, StyledFormMixin, forms.Form):
    SORT_CHOICES = [
        ("-date", _("Newest first")),
        ("date", _("Oldest first")),
        ("-amount", _("Largest amount")),
        ("amount", _("Smallest amount")),
        ("description", _("Description A–Z")),
    ]

    q = forms.CharField(
        required=False,
        label=_("Search"),
        widget=forms.TextInput(attrs={"placeholder": _("Search description, note or tag…"), "type": "search"}),
    )
    kind = forms.ChoiceField(
        required=False, label=_("Kind"), choices=[("", _("All types"))] + Transaction.Kind.choices
    )
    currency = forms.ChoiceField(
        required=False,
        label=_("Currency"),
        choices=[("", _("All currencies"))] + list(Account.Currency.choices),
    )
    category = forms.ModelChoiceField(
        required=False, label=_("Category"), queryset=Category.objects.none(), empty_label=_("All categories")
    )
    account = forms.ModelChoiceField(
        required=False, label=_("Account"), queryset=Account.objects.none(), empty_label=_("All accounts")
    )
    date_from = forms.DateField(required=False, label=_("From"), widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(required=False, label=_("To"), widget=forms.DateInput(attrs={"type": "date"}))
    min_amount = forms.DecimalField(required=False, min_value=Decimal("0"), label=_("Min amount"))
    max_amount = forms.DecimalField(required=False, min_value=Decimal("0"), label=_("Max amount"))
    sort = forms.ChoiceField(required=False, label=_("Sort"), choices=SORT_CHOICES)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.available_to(self.user)
        self.fields["account"].queryset = Account.objects.filter(owner=self.user)
        amount_help = _("Compared in each transaction's account currency; filter by currency for a single unit.")
        self.fields["min_amount"].help_text = amount_help
        self.fields["max_amount"].help_text = amount_help

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("date_from"), cleaned.get("date_to")
        if start and end and start > end:
            self.add_error("date_to", gettext("The end date must be after the start date."))
        low, high = cleaned.get("min_amount"), cleaned.get("max_amount")
        if low is not None and high is not None and low > high:
            self.add_error("max_amount", gettext("The maximum must be larger than the minimum."))
        return cleaned


def parse_month(value: str | None, default: date) -> date:
    """Parse ``YYYY-MM`` from a query string; fall back to ``default`` if invalid."""
    try:
        year, month = (int(part) for part in (value or "").split("-"))
        return date(year, month, 1)
    except (TypeError, ValueError):
        return default.replace(day=1)

"""Views stay thin: they handle HTTP, forms and messages, and delegate all
business rules to the domain classes (TransactionService, MonthlySummary,
TransactionFilter, exporters, SafeDeleteMixin)."""

from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import Http404, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, ListView, TemplateView, UpdateView

from .domain.exceptions import BusinessRuleError
from .domain.exchange import get_converter
from .domain.exporters import EXPORTERS, exporter_for
from .domain.formatting import format_currency, to_money
from .domain.reports import MonthlySummary, shift_month
from .domain.services import TransactionService
from .filters import TransactionFilter
from .forms import (
    AccountForm,
    BaseCurrencyForm,
    BudgetForm,
    CategoryForm,
    TransactionForm,
    parse_month,
)
from .models import (
    Account,
    Budget,
    Category,
    Transaction,
    get_user_base_currency,
    get_user_preference,
    set_user_base_currency,
)


# ---------------------------------------------------------------------------
# Reusable mixins
# ---------------------------------------------------------------------------
class OwnerQuerysetMixin(LoginRequiredMixin):
    """Limit every query to the logged-in user's own records.

    Another user's record therefore returns 404, which also hides that it exists.
    """

    def get_queryset(self):
        return super().get_queryset().filter(owner=self.request.user)


class UserFormKwargsMixin:
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs


class StaffRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Only administrators (staff users) may continue."""

    def test_func(self):
        return self.request.user.is_staff


class SafeDeleteViewMixin:
    """DeleteView that shows a message instead of crashing when a record is in use."""

    success_message = _("Deleted.")

    def form_valid(self, form):
        obj = self.get_object()
        try:
            obj.delete_safely()
        except BusinessRuleError as exc:
            messages.error(self.request, exc.message)
            return redirect(self.get_error_url(obj))
        messages.success(self.request, self.success_message)
        return HttpResponseRedirect(self.get_success_url())

    def get_error_url(self, obj):
        return self.request.META.get("HTTP_REFERER") or self.get_success_url()


# ---------------------------------------------------------------------------
# Home and dashboard
# ---------------------------------------------------------------------------
class HomeView(TemplateView):
    template_name = "tracker/home.html"

    def get(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("dashboard")
        return super().get(request, *args, **kwargs)


class DashboardView(LoginRequiredMixin, TemplateView):
    template_name = "tracker/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        today = timezone.localdate()
        month = min(parse_month(self.request.GET.get("month"), today), today.replace(day=1))
        summary = MonthlySummary(self.request.user, month)
        accounts = list(Account.objects.filter(owner=self.request.user))
        base_currency = summary.display_currency
        for account in accounts:
            account.converted_balance = (
                summary.converter.convert(account.balance, account.currency, base_currency)
                if account.currency != base_currency
                else None
            )
        preference = get_user_preference(self.request.user)
        context.update(
            summary=summary,
            accounts=accounts,
            has_accounts=bool(accounts),
            base_currency=base_currency,
            currency_confirmed=bool(preference and preference.currency_confirmed),
            base_currency_form=BaseCurrencyForm(initial={"base_currency": base_currency}),
        )
        return context


class BaseCurrencyUpdateView(LoginRequiredMixin, View):
    """Persist the user's preferred standard dashboard currency."""

    def post(self, request, *args, **kwargs):
        form = BaseCurrencyForm(request.POST)
        next_url = request.POST.get("next") or reverse("dashboard")
        if not url_has_allowed_host_and_scheme(
            next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            next_url = reverse("dashboard")
        if form.is_valid():
            code = form.cleaned_data["base_currency"]
            set_user_base_currency(request.user, code)
            messages.success(request, gettext("Standard dashboard currency set to %(code)s.") % {"code": code})
        else:
            messages.error(request, gettext("Choose a valid currency from the list."))
        return redirect(next_url)


class ExchangeRateView(LoginRequiredMixin, View):
    """Return live conversion details for the transaction form preview."""

    def get(self, request, *args, **kwargs):
        from_currency = (request.GET.get("from") or "").upper()
        to_currency = (request.GET.get("to") or "").upper()
        valid = set(Account.Currency.values)
        if from_currency not in valid or to_currency not in valid:
            return JsonResponse({"error": gettext("Choose valid ISO currency codes.")}, status=400)

        amount_raw = request.GET.get("amount", "")
        amount = None
        if amount_raw != "":
            try:
                amount = Decimal(amount_raw)
            except InvalidOperation:
                return JsonResponse({"error": gettext("Invalid amount.")}, status=400)
            if amount <= 0:
                return JsonResponse({"error": gettext("Amount must be positive.")}, status=400)

        converter = get_converter()
        rate = converter.rate(from_currency, to_currency)
        payload = {
            "from": from_currency,
            "to": to_currency,
            "same_currency": from_currency == to_currency,
            "rate": f"{rate:.6f}".rstrip("0").rstrip("."),
        }
        if amount is not None:
            converted = converter.convert(amount, from_currency, to_currency)
            payload.update(
                converted=str(converted),
                formatted_original=format_currency(amount, from_currency),
                formatted_converted=format_currency(converted, to_currency),
            )
        return JsonResponse(payload)


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------
class TransactionListView(LoginRequiredMixin, ListView):
    template_name = "tracker/transaction_list.html"
    context_object_name = "transactions"
    paginate_by = 15

    def get_queryset(self):
        self.filter = TransactionFilter(self.request.user, self.request.GET)
        return self.filter.queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            filter=self.filter,
            form=self.filter.form,
            totals=self.filter.totals(),
            export_formats=list(EXPORTERS),
            has_any=Transaction.objects.filter(owner=self.request.user).exists(),
        )
        return context


class TransactionDetailView(OwnerQuerysetMixin, DetailView):
    model = Transaction
    template_name = "tracker/transaction_detail.html"

    def get_queryset(self):
        return super().get_queryset().select_related("category", "account").prefetch_related("tags")


class TransactionFormMixin(UserFormKwargsMixin):
    """Shared create/update logic: run the service and turn rule errors into form errors."""

    model = Transaction
    form_class = TransactionForm
    template_name = "tracker/transaction_form.html"

    def run_service(self, service, txn, tags):
        raise NotImplementedError

    def form_valid(self, form):
        service = TransactionService(self.request.user)
        txn = form.save(commit=False)
        try:
            with transaction.atomic():
                self.object = self.run_service(service, txn, form.tag_objects())
        except BusinessRuleError as exc:
            field = exc.field if exc.field in form.fields else None
            form.add_error(field, exc.message)
            return self.form_invalid(form)
        messages.success(self.request, self.success_text())
        for warning in service.warnings:
            messages.warning(self.request, warning)
        return redirect(self.get_success_url())

    def get_success_url(self):
        next_url = self.request.POST.get("next")
        if next_url == "list":
            return reverse("transaction-list")
        return self.object.get_absolute_url()


class TransactionCreateView(LoginRequiredMixin, TransactionFormMixin, CreateView):
    def get_initial(self):
        initial = super().get_initial()
        kind = self.request.GET.get("kind")
        if kind in Transaction.Kind.values:
            initial["kind"] = kind
        account = Account.objects.filter(owner=self.request.user).first()
        if account:
            initial["account"] = account
        return initial

    def get(self, request, *args, **kwargs):
        if not Account.objects.filter(owner=request.user).exists():
            messages.info(request, gettext("Add an account first – transactions need an account to come from."))
            return redirect("account-create")
        return super().get(request, *args, **kwargs)

    def run_service(self, service, txn, tags):
        return service.record(txn, tags=tags)

    def success_text(self):
        if self.object.is_converted:
            orig = format_currency(self.object.original_amount, self.object.original_currency)
            return gettext("%(kind)s of %(amount)s (converted from %(original)s) recorded.") % {
                "kind": self.object.get_kind_display(),
                "amount": self.object.account.format_money(self.object.amount),
                "original": orig,
            }
        return gettext("%(kind)s of %(amount)s recorded.") % {
            "kind": self.object.get_kind_display(),
            "amount": self.object.account.format_money(self.object.amount),
        }


class TransactionUpdateView(OwnerQuerysetMixin, TransactionFormMixin, UpdateView):
    def run_service(self, service, txn, tags):
        return service.update(txn, tags=tags)

    def success_text(self):
        return gettext("Transaction updated.")


class TransactionDeleteView(OwnerQuerysetMixin, DeleteView):
    model = Transaction
    template_name = "tracker/confirm_delete.html"
    success_url = reverse_lazy("transaction-list")

    def form_valid(self, form):
        txn = self.get_object()
        try:
            TransactionService(self.request.user).delete(txn)
        except BusinessRuleError as exc:
            messages.error(self.request, exc.message)
            return redirect(txn.get_absolute_url())
        messages.success(self.request, gettext("Transaction deleted and the account balance was corrected."))
        return HttpResponseRedirect(self.success_url)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            kind_label=pgettext_lazy("object to delete", "transaction"),
            consequence=_("The account balance will be corrected automatically."),
            cancel_url=self.object.get_absolute_url(),
        )
        return context


class TransactionExportView(LoginRequiredMixin, View):
    def get(self, request, fmt):
        if fmt not in EXPORTERS:
            raise Http404("Unknown export format")
        transactions = TransactionFilter(request.user, request.GET).queryset
        return exporter_for(fmt, transactions).as_response()


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------
class AccountListView(OwnerQuerysetMixin, ListView):
    model = Account
    template_name = "tracker/account_list.html"
    context_object_name = "accounts"

    def get_queryset(self):
        return super().get_queryset().annotate(txn_count=Count("transactions"))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        accounts = list(context["accounts"])
        base_currency = get_user_base_currency(self.request.user)
        converter = get_converter()
        exact_net_worth = Decimal("0")
        exact_available = Decimal("0")
        source_currencies: set[str] = set()
        for account in accounts:
            source_currencies.add(account.currency)
            exact_net_worth += converter.convert_exact(account.balance, account.currency, base_currency)
            exact_available += converter.convert_exact(
                account.available_funds, account.currency, base_currency
            )
            account.converted_balance = (
                converter.convert(account.balance, account.currency, base_currency)
                if account.currency != base_currency
                else None
            )
        context["accounts"] = accounts
        context["base_currency"] = base_currency
        context["currency_totals"] = (
            [
                {
                    "currency": base_currency,
                    "net_worth": to_money(exact_net_worth, base_currency),
                    "total_available": to_money(exact_available, base_currency),
                    "converted_from": sorted(c for c in source_currencies if c != base_currency),
                }
            ]
            if accounts
            else []
        )
        return context


class AccountDetailView(OwnerQuerysetMixin, DetailView):
    model = Account
    template_name = "tracker/account_detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        txns = self.object.transactions.select_related("category")
        context["transactions"] = txns[:20]
        context["txn_count"] = txns.count()
        totals = txns.values("kind").annotate(total=Sum("amount")).order_by()
        context["totals"] = {row["kind"]: row["total"] for row in totals}
        return context


class AccountCreateView(LoginRequiredMixin, UserFormKwargsMixin, CreateView):
    model = Account
    form_class = AccountForm
    template_name = "tracker/simple_form.html"
    extra_context = {
        "title": _("New account"),
        "subtitle": _("Wallets, bank accounts and credit cards."),
        "back_url": reverse_lazy("account-list"),
    }

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, gettext("Account “%(name)s” created.") % {"name": self.object.name})
        return response


class AccountUpdateView(OwnerQuerysetMixin, UserFormKwargsMixin, UpdateView):
    model = Account
    form_class = AccountForm
    template_name = "tracker/simple_form.html"
    extra_context = {
        "title": _("Edit account"),
        "subtitle": _("The balance itself changes only through transactions."),
        "back_url": reverse_lazy("account-list"),
    }

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, gettext("Account updated."))
        return response


class AccountDeleteView(OwnerQuerysetMixin, SafeDeleteViewMixin, DeleteView):
    model = Account
    template_name = "tracker/confirm_delete.html"
    success_url = reverse_lazy("account-list")
    success_message = _("Account deleted.")

    def get_error_url(self, obj):
        return obj.get_absolute_url()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            kind_label=pgettext_lazy("object to delete", "account"),
            consequence=_("Accounts that still have transactions cannot be deleted."),
            cancel_url=self.object.get_absolute_url(),
        )
        return context


# ---------------------------------------------------------------------------
# Categories (users manage their own; staff manage the shared defaults)
# ---------------------------------------------------------------------------
class CategoryListView(LoginRequiredMixin, ListView):
    template_name = "tracker/category_list.html"
    context_object_name = "categories"

    def get_queryset(self):
        user = self.request.user
        return Category.objects.available_to(user).annotate(
            txn_count=Count("transactions", filter=Q(transactions__owner=user))
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        categories = context["categories"]
        context["expense_categories"] = [c for c in categories if c.kind == Category.Kind.EXPENSE]
        context["income_categories"] = [c for c in categories if c.kind == Category.Kind.INCOME]
        return context


class CategoryFormViewMixin(UserFormKwargsMixin):
    model = Category
    form_class = CategoryForm
    template_name = "tracker/simple_form.html"
    success_url = reverse_lazy("category-list")
    default = False  # True for the staff views that edit shared categories

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["default"] = self.default
        return kwargs

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, gettext("Category “%(name)s” saved.") % {"name": self.object.name})
        return response


class CategoryCreateView(LoginRequiredMixin, CategoryFormViewMixin, CreateView):
    extra_context = {
        "title": _("New category"),
        "subtitle": _("Your own category, visible only to you."),
        "back_url": reverse_lazy("category-list"),
    }

    def get_initial(self):
        kind = self.request.GET.get("kind")
        return {"kind": kind} if kind in Category.Kind.values else {}


class CategoryUpdateView(OwnerQuerysetMixin, CategoryFormViewMixin, UpdateView):
    extra_context = {"title": _("Edit category"), "back_url": reverse_lazy("category-list")}


class CategoryDeleteView(OwnerQuerysetMixin, SafeDeleteViewMixin, DeleteView):
    model = Category
    template_name = "tracker/confirm_delete.html"
    success_url = reverse_lazy("category-list")
    success_message = _("Category deleted.")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            kind_label=pgettext_lazy("object to delete", "category"),
            consequence=_("Categories used by transactions cannot be deleted. Budgets for it are removed."),
            cancel_url=reverse("category-list"),
        )
        return context


class DefaultCategoryQuerysetMixin(StaffRequiredMixin):
    def get_queryset(self):
        return Category.objects.filter(owner__isnull=True)


class DefaultCategoryCreateView(StaffRequiredMixin, CategoryFormViewMixin, CreateView):
    default = True
    success_url = reverse_lazy("manage-dashboard")
    extra_context = {
        "title": _("New default category"),
        "subtitle": _("Shared with every user."),
        "back_url": reverse_lazy("manage-dashboard"),
    }


class DefaultCategoryUpdateView(DefaultCategoryQuerysetMixin, CategoryFormViewMixin, UpdateView):
    default = True
    success_url = reverse_lazy("manage-dashboard")
    extra_context = {
        "title": _("Edit default category"),
        "subtitle": _("Changes apply to every user."),
        "back_url": reverse_lazy("manage-dashboard"),
    }


class DefaultCategoryDeleteView(DefaultCategoryQuerysetMixin, SafeDeleteViewMixin, DeleteView):
    model = Category
    template_name = "tracker/confirm_delete.html"
    success_url = reverse_lazy("manage-dashboard")
    success_message = _("Default category deleted.")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            kind_label=pgettext_lazy("object to delete", "default category"),
            consequence=_("It disappears for every user. Categories in use cannot be deleted."),
            cancel_url=reverse("manage-dashboard"),
        )
        return context


# ---------------------------------------------------------------------------
# Budgets
# ---------------------------------------------------------------------------
class BudgetListView(LoginRequiredMixin, TemplateView):
    template_name = "tracker/budget_list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        today = timezone.localdate()
        month = parse_month(self.request.GET.get("month"), today)
        budgets = list(
            Budget.objects.filter(owner=self.request.user, month=month).select_related("category")
        )
        currency_groups = {}
        for budget in budgets:
            group = currency_groups.setdefault(
                budget.currency,
                {"currency": budget.currency, "budgets": [], "total_limit": 0, "total_spent": 0},
            )
            group["budgets"].append(budget)
            group["total_limit"] += budget.allowance
            group["total_spent"] += budget.spent
        for group in currency_groups.values():
            group["total_percent"] = (
                int(group["total_spent"] / group["total_limit"] * 100)
                if group["total_limit"]
                else 0
            )
        context.update(
            month=month,
            previous_month=shift_month(month, -1),
            next_month=shift_month(month, 1),
            budgets=budgets,
            currency_groups=list(currency_groups.values()),
            policies=Budget.Policy,
        )
        return context


class BudgetFormViewMixin(UserFormKwargsMixin):
    model = Budget
    form_class = BudgetForm
    template_name = "tracker/budget_form.html"

    def get_success_url(self):
        return self.object.get_absolute_url()

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, gettext("Budget for %(category)s saved.") % {"category": self.object.category.display_name})
        return response


class BudgetCreateView(LoginRequiredMixin, BudgetFormViewMixin, CreateView):
    extra_context = {"title": _("New budget")}

    def get_initial(self):
        month = parse_month(self.request.GET.get("month"), timezone.localdate())
        return {
            "month": month,
            "policy": Budget.Policy.WARNING,
            "currency": get_user_base_currency(self.request.user),
        }


class BudgetUpdateView(OwnerQuerysetMixin, BudgetFormViewMixin, UpdateView):
    extra_context = {"title": _("Edit budget")}


class BudgetDeleteView(OwnerQuerysetMixin, DeleteView):
    model = Budget
    template_name = "tracker/confirm_delete.html"

    def get_success_url(self):
        return self.object.get_absolute_url()

    def form_valid(self, form):
        messages.success(self.request, gettext("Budget deleted. Your transactions were not changed."))
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            kind_label=pgettext_lazy("object to delete", "budget"),
            consequence=_("Only the spending limit is removed; transactions stay."),
            cancel_url=self.object.get_absolute_url(),
        )
        return context


# ---------------------------------------------------------------------------
# Administrator area
# ---------------------------------------------------------------------------
class ManageDashboardView(StaffRequiredMixin, TemplateView):
    template_name = "tracker/manage_dashboard.html"

    def get_context_data(self, **kwargs):
        from django.contrib.auth import get_user_model

        context = super().get_context_data(**kwargs)
        User = get_user_model()
        context["users"] = User.objects.annotate(
            txn_count=Count("transaction_set", distinct=True),
            account_count=Count("account_set", distinct=True),
        ).order_by("-date_joined")
        context["default_categories"] = Category.objects.filter(owner__isnull=True).annotate(
            txn_count=Count("transactions")
        )
        context["stats"] = {
            "users": User.objects.count(),
            "transactions": Transaction.objects.count(),
            "accounts": Account.objects.count(),
            "budgets": Budget.objects.count(),
        }
        return context

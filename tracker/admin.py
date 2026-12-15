from django.contrib import admin

from .models import Account, Budget, Category, Tag, Transaction, UserPreference


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "kind", "balance", "credit_limit")
    list_filter = ("kind",)
    search_fields = ("name", "owner__username")
    readonly_fields = ("balance",)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "icon", "kind", "owner")
    list_filter = ("kind",)
    search_fields = ("name",)


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ("name", "owner")
    search_fields = ("name",)


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = (
        "date",
        "description",
        "kind",
        "amount",
        "original_amount",
        "original_currency",
        "category",
        "account",
        "owner",
    )
    list_filter = ("kind", "date")
    search_fields = ("description", "note")
    date_hierarchy = "date"


@admin.register(UserPreference)
class UserPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "base_currency", "currency_confirmed")
    search_fields = ("user__username", "base_currency")


@admin.register(Budget)
class BudgetAdmin(admin.ModelAdmin):
    list_display = ("category", "month", "limit", "policy", "owner")
    list_filter = ("policy", "month")

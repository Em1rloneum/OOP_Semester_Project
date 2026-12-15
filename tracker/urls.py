from django.urls import path

from . import views

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("dashboard/", views.DashboardView.as_view(), name="dashboard"),
    path("settings/currency/", views.BaseCurrencyUpdateView.as_view(), name="base-currency-update"),
    path("exchange-rate/", views.ExchangeRateView.as_view(), name="exchange-rate"),
    # Transactions
    path("transactions/", views.TransactionListView.as_view(), name="transaction-list"),
    path("transactions/new/", views.TransactionCreateView.as_view(), name="transaction-create"),
    path("transactions/export/<str:fmt>/", views.TransactionExportView.as_view(), name="transaction-export"),
    path("transactions/<int:pk>/", views.TransactionDetailView.as_view(), name="transaction-detail"),
    path("transactions/<int:pk>/edit/", views.TransactionUpdateView.as_view(), name="transaction-update"),
    path("transactions/<int:pk>/delete/", views.TransactionDeleteView.as_view(), name="transaction-delete"),
    # Accounts
    path("accounts/", views.AccountListView.as_view(), name="account-list"),
    path("accounts/new/", views.AccountCreateView.as_view(), name="account-create"),
    path("accounts/<int:pk>/", views.AccountDetailView.as_view(), name="account-detail"),
    path("accounts/<int:pk>/edit/", views.AccountUpdateView.as_view(), name="account-update"),
    path("accounts/<int:pk>/delete/", views.AccountDeleteView.as_view(), name="account-delete"),
    # Categories
    path("categories/", views.CategoryListView.as_view(), name="category-list"),
    path("categories/new/", views.CategoryCreateView.as_view(), name="category-create"),
    path("categories/<int:pk>/edit/", views.CategoryUpdateView.as_view(), name="category-update"),
    path("categories/<int:pk>/delete/", views.CategoryDeleteView.as_view(), name="category-delete"),
    # Budgets
    path("budgets/", views.BudgetListView.as_view(), name="budget-list"),
    path("budgets/new/", views.BudgetCreateView.as_view(), name="budget-create"),
    path("budgets/<int:pk>/edit/", views.BudgetUpdateView.as_view(), name="budget-update"),
    path("budgets/<int:pk>/delete/", views.BudgetDeleteView.as_view(), name="budget-delete"),
    # Administrator area
    path("manage/", views.ManageDashboardView.as_view(), name="manage-dashboard"),
    path("manage/categories/new/", views.DefaultCategoryCreateView.as_view(), name="default-category-create"),
    path("manage/categories/<int:pk>/edit/", views.DefaultCategoryUpdateView.as_view(), name="default-category-update"),
    path("manage/categories/<int:pk>/delete/", views.DefaultCategoryDeleteView.as_view(), name="default-category-delete"),
]

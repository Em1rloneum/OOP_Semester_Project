# Test Results

Command: `python manage.py test`  
Date: 2026-12-16

Environment: Python 3.13.0, Django 5.2.19, SQLite

**Result: Ran 149 tests in 12.5s – OK**

## Requirement coverage (section 7 of the brief)

| Required scenario | Tests |
|---|---|
| A valid record can be created and retrieved | `test_create_and_retrieve_transaction`, `test_create_account_with_opening_balance`, `test_category_crud`, `test_budget_create_and_duplicate_prevention` |
| Existing records can be updated and deleted by authorized users | `test_update_transaction`, `test_delete_asks_for_confirmation_first`, `test_category_crud`, `test_account_type_change_uses_the_selected_proxy_type`, `test_staff_can_manage_default_categories` |
| Invalid form submissions produce validation errors | `test_invalid_submission_shows_errors_and_saves_nothing`, `test_account_form_rejects_duplicate_name_and_cash_limit`, `test_invalid_category_colour_is_rejected`, `test_mismatched_passwords_show_error`, `test_duplicate_email_is_rejected` |
| Unauthenticated users cannot access restricted operations | `test_anonymous_users_are_redirected_to_login`, `test_anonymous_post_cannot_create_records`, `test_users_cannot_see_or_edit_other_users_records`, `test_admin_panel_is_staff_only`, `test_regular_users_cannot_edit_default_categories` |
| Business rules prevent invalid operations | `test_cash_overspending_is_blocked_and_nothing_is_saved`, `test_credit_card_can_spend_up_to_limit_only`, `test_strict_budget_requires_a_reason_above_the_limit`, `test_deleting_spent_income_from_cash_is_blocked`, `test_category_in_use_cannot_be_deleted`, `test_business_rule_error_is_shown_on_the_form` |
| Strict-budget exceptions keep the reason and the correct balance | `test_strict_expense_can_be_retried_with_a_reason`, `test_reason_cannot_override_available_funds`, `test_update_respects_strict_budget_without_double_counting` |
| Related objects are stored and retrieved correctly | `test_related_objects_are_stored_and_retrieved`, `test_moving_to_another_account_updates_both`, `test_default_categories_are_available_to_everyone` |
| Currencies remain distinct in accounts, budgets, reports and transaction filters | `test_account_currency_cannot_change_after_transactions_exist`, `test_budgets_are_applied_only_to_the_matching_currency`, `test_dashboard_groups_totals_by_currency`, `test_currency_filter_keeps_totals_in_that_currency` |
| Currency picker supports the full searchable catalog | `test_currency_picker_includes_all_codes_and_is_searchable` |
| Currency-specific decimal precision is validated and preserved | `test_currency_minor_units_are_enforced_and_preserved`, `test_account_form_rejects_fractional_amount_for_zero_decimal_currency`, `test_export_formats_currency_minor_units` |
| Category emoji picker and custom icon input are available | `test_category_icon_form_offers_picker_and_custom_entry`, `test_category_crud` |
| Search or filtering returns the expected results | `test_search_by_description`, `test_filter_by_kind_and_amount`, `test_sort_by_amount`, `test_no_results_message`, `test_search_results_only_include_own_records`, `test_csv_export_respects_filters` |
| The interface can be switched to Russian and every marked string is translated | `test_switching_to_russian_is_remembered`, `test_browser_language_is_used_when_nothing_was_chosen`, `test_russian_catalogue_is_complete`, `test_compiled_file_is_up_to_date`, `test_transaction_pages`, `test_form_labels_and_errors`, `test_budget_policy_messages_speak_russian`, `test_dates_use_russian_formats` |
| The core OOP methods produce the expected behavior | `test_loading_base_account_returns_specialised_subclass`, `test_available_funds_differs_per_account_type`, `test_same_call_behaves_differently_per_policy`, `test_budget_policy_is_abstract`, `test_exporter_is_abstract`, `test_rollover_adds_unspent_money_from_last_month` |

## Run summary

```text
Found 149 test(s).
Ran 149 tests in 12.536s
OK
System check identified no issues (0 silenced).
```

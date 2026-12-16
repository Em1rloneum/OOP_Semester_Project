# BudgetWise – Object-Oriented Design Report

This report explains where and why the four pillars of object-oriented
programming are used in BudgetWise, how the models relate to each other, and
which business rules the application enforces.

Django already uses OOP internally (every model, form and view is a class).
This report focuses on the classes **we designed ourselves** to model the
problem: the account hierarchy, the budget policies, the transaction service,
the exporters and the reports.

---

## 1. Our own classes at a glance

| Class | File | Role |
|---|---|---|
| `TimeStampedModel`, `OwnedModel` | `tracker/models.py` | Abstract base models (inheritance) |
| `SafeDeleteMixin` | `tracker/models.py` | Reusable "delete only if not in use" behaviour |
| `Account` → `CashAccount`, `BankAccount`, `CreditCardAccount` | `tracker/models.py` | Account hierarchy with polymorphic spending rules |
| `Category`, `Tag`, `Transaction`, `Budget` | `tracker/models.py` | Main domain entities |
| `BudgetPolicy` (abstract) → `StrictPolicy`, `WarningPolicy`, `RolloverPolicy` | `tracker/domain/policies.py` | What happens when a budget would be exceeded |
| `PolicyDecision` | `tracker/domain/policies.py` | Immutable result object returned by a policy |
| `TransactionService` | `tracker/domain/services.py` | The only place that changes money; enforces all rules |
| `MonthlySummary` | `tracker/domain/reports.py` | Dashboard calculations |
| `TransactionExporter` (abstract) → `CsvExporter`, `JsonExporter` | `tracker/domain/exporters.py` | Export the filtered transactions |
| `TransactionFilter` | `tracker/filters.py` | Search, filtering and sorting |
| `BusinessRuleError` → `InsufficientFundsError`, `BudgetExceededError`, `RecordInUseError`, `OwnershipError` | `tracker/domain/exceptions.py` | Rule violations as exceptions |
| `UserOnboarding` | `users/services.py` | Sets up a new user (starter wallet) |
| `StyledFormMixin`, `UserFormMixin` | `tracker/forms.py` | Reusable form behaviour |
| `PoCatalog`, `PoEntry`, `MoWriter`, `MessageExtractor` | `tracker/translations.py` | Read, check and compile the Russian translation without GNU gettext |

That is well over the required minimum of 4 meaningful classes. Each has one
clear responsibility, so no single class does everything.

---

## 2. Encapsulation

> *Keep data and the operations on it together, and control how the data can change.*

**`Account` – the balance is protected.**
`balance` is declared with `editable=False`, so it cannot appear in any form
or be typed in by a user. It only changes through methods that check the rules
first:

```python
def withdraw(self, amount):
    if not self.can_withdraw(amount):
        raise InsufficientFundsError(self.insufficient_funds_message(amount))
    self.balance -= amount

def deposit(self, amount): ...
def apply_change(self, delta): ...   # negative = withdraw, positive = deposit
```

*Why:* if any code could set `balance` directly, account totals could drift
away from the transactions. Keeping the operations inside the class means the
rule can never be skipped. A test proves that posting `balance=9999` to the
edit form has no effect.

**`TransactionService` – one gatekeeper for money.**
Recording, editing and deleting a transaction all go through
`TransactionService.record()`, `update()` and `delete()`. The service checks
ownership, the category type, the budget policy and the account funds, and
only then saves, inside a database transaction (`@atomic`). Its helper methods
(`_validate`, `_check_budget`, `_locked_account`) are private by convention
(leading underscore). Warnings are exposed through a read-only `warnings`
property.

*Why:* the views stay small, and the rules live in one tested class instead of
being copied into several views.

**`Budget` – read-only calculated properties.**
`spent`, `allowance`, `remaining`, `percent_used` and `status` are properties.
Templates and other classes simply ask `budget.remaining` without knowing how
it is calculated.

**`MonthlySummary` and `TransactionFilter`** hide their database queries
behind simple attributes (`summary.currency_summaries`, `filter.queryset`).
Dashboard totals are grouped by currency so unlike values are never combined.
Money fields retain up to four decimal places, while validation and formatting
follow each currency's ISO minor-unit precision.

---

## 3. Inheritance

> *Create specialised classes from more general ones to reuse code.*

**Abstract base models**

```
TimeStampedModel (abstract)        created_at, updated_at
 └── OwnedModel (abstract)         owner + is_owned_by()
      ├── Account
      ├── Tag
      ├── Transaction
      └── Budget
```

*Why:* every record needs timestamps, and most belong to one user. Writing
these fields once in a base class avoids repeating them in four models.
`Category` inherits only from `TimeStampedModel`, because its owner is
optional (default categories have no owner).

**The account hierarchy (Django proxy models)**

```
Account
 ├── CashAccount
 ├── BankAccount
 └── CreditCardAccount
```

All three share one database table, but each subclass overrides behaviour.
`Account.from_db()` automatically turns every loaded account into the right
subclass, so `Account.objects.get(...)` returns a real `CreditCardAccount`
object when the account is a credit card.

*Why proxy models:* the account types store the same data and differ only in
behaviour. Proxy inheritance gives each type its own class without needing
extra tables or joins.

**Policy hierarchy with multiple levels**

```
BudgetPolicy (abstract)
 ├── StrictPolicy
 └── WarningPolicy
      └── RolloverPolicy
```

`RolloverPolicy` *extends* `WarningPolicy`: it reuses the "warn when over"
behaviour and only overrides `allowance()`, calling `super().allowance()` and
adding last month's unspent money.

**Mixins** – `SafeDeleteMixin` (models), `StyledFormMixin` and
`UserFormMixin` (forms), and `OwnerQuerysetMixin` and `StaffRequiredMixin`
(views) each add one reusable behaviour through multiple inheritance.

**Exception hierarchy** – `InsufficientFundsError`, `BudgetExceededError`
and the others inherit from `BusinessRuleError`, so a view can catch every rule
violation with a single `except BusinessRuleError`.

---

## 4. Polymorphism

> *The same method call behaves differently depending on the object's class.*

**Example 1 – account spending rules.** The service calls
`account.withdraw(amount)` without checking which kind of account it has.
Each subclass answers `available_funds` and `insufficient_funds_message()`
in its own way:

| Class | `available_funds` | Message when blocked |
|---|---|---|
| `CashAccount` | `balance` | "Not enough cash in Wallet…" |
| `BankAccount` | `balance + overdraft` | "…would go past its overdraft…" |
| `CreditCardAccount` | `balance + credit limit` | "…would exceed the credit limit…" |

`limit_description()`, `icon` and `type_label` are also polymorphic. The
accounts page shows each card correctly by calling the same attributes.

**Example 2 – budget policies.**

```python
decision = budget.get_policy().evaluate(amount)
```

The service never asks "is this a strict budget?". The same `evaluate()`
call returns:

- `StrictPolicy` asks for a reason above the limit. Once the reason is supplied, the service records the expense and its explanation.
- `WarningPolicy` → `allowed=True` with a warning message
- `RolloverPolicy` → a larger allowance, then the same behaviour as `WarningPolicy`

The test `test_same_call_behaves_differently_per_policy` shows this directly.

**Example 3 – exporters.** `exporter.as_response()` produces a CSV file for
`CsvExporter` and a JSON file for `JsonExporter`. Each subclass implements
`render()` differently.

*Why:* adding a new account type, budget policy or export format means writing
one new class. No `if/elif` chains elsewhere in the code need changing.

---

## 5. Abstraction

> *Hide the implementation behind a simple, common interface.*

**`BudgetPolicy` is an abstract base class** (`abc.ABC`). It defines the
interface (`allowance()`, `evaluate()`) and declares `on_over_limit()` as an
`@abstractmethod`, which every concrete policy must implement. Trying to
create a `BudgetPolicy` directly raises `TypeError` (this is tested).

`evaluate()` is a **template method**: the shared steps (work out the new
total, check the 80 % warning threshold) are written once in the base class,
and only the "over the limit" decision is left to the subclasses.

**`TransactionExporter` is an abstract base class.** `render()` is abstract.
The base class handles building rows, the file name and the HTTP download
response.

**Factories hide which class is created.** `policy_for(budget)` and
`exporter_for("csv", ...)` return the right object, and the caller only ever
uses the abstract interface.

**`TransactionService` and `MonthlySummary`** are abstractions too: views
call `service.record(txn)` or read `summary.spending_by_category` without
knowing about row locking, balance arithmetic or SQL aggregation.

---

## 6. Models and relationships

```mermaid
erDiagram
    USER ||--o{ ACCOUNT : owns
    USER ||--o{ CATEGORY : "owns (optional)"
    USER ||--o{ TRANSACTION : owns
    USER ||--o{ BUDGET : owns
    USER ||--o{ TAG : owns
    ACCOUNT ||--o{ TRANSACTION : "has (PROTECT)"
    CATEGORY ||--o{ TRANSACTION : "classifies (PROTECT)"
    CATEGORY ||--o{ BUDGET : "is limited by"
    TRANSACTION }o--o{ TAG : "tagged with"
```

| Relationship | Type | Notes |
|---|---|---|
| User → Account, Transaction, Budget, Tag | One-to-many | Every query filters by owner, so users only see their own data |
| User → Category | One-to-many, optional | `owner = NULL` means a shared default category |
| Account → Transaction | One-to-many | `on_delete=PROTECT`: an account with transactions cannot be deleted |
| Category → Transaction | One-to-many | `PROTECT`, same reason |
| Category → Budget | One-to-many | One budget per category, month and currency (unique constraint) |
| Transaction ↔ Tag | **Many-to-many** | e.g. a transaction tagged both "travel" and "work" |

**Database constraints**

- `unique_account_name_per_user`, `unique_category_per_owner`, `unique_default_category`, `unique_tag_per_user`, `unique_budget_per_category_month_currency`
- `CHECK` constraints: transaction amount > 0, budget limit > 0, credit limit ≥ 0

**Field validation** – minimum amounts, no future dates
(`validate_not_in_future`), hex colour format, and category type matching the
transaction type (`Transaction.clean()`).

---

## 7. Business rules

| # | Rule | Where it is enforced |
|---|---|---|
| 1 | An account cannot be overdrawn beyond what its type allows (cash ≥ 0, bank ≥ −overdraft, card ≥ −credit limit) | `Account.withdraw()` + subclasses, called by `TransactionService` |
| 2 | An expense must respect its category's budget policy for that month (strict requires a reason, flexible warns, rollover extends) | `BudgetPolicy.evaluate()` via `TransactionService._check_budget()` |
| 3 | Editing or deleting a transaction must keep balances valid; deleting income that was already spent is refused | `TransactionService.update()` / `delete()` |
| 4 | A transaction's category type must match its type (expense vs. income) | `TransactionService._validate()`, `Transaction.clean()`, `TransactionForm.clean()` |
| 5 | Accounts and categories that are still used by transactions cannot be deleted | `SafeDeleteMixin.delete_safely()` + `on_delete=PROTECT` |
| 6 | One budget per category, month and currency; budgets only for expense categories and valid currency precision | Unique constraint + `Budget.clean()` + `BudgetForm.clean()` |
| 7 | Users only see and change their own data; only administrators manage default categories | `OwnerQuerysetMixin`, `StaffRequiredMixin`, ownership checks in the service |

Every rule is checked **before** anything is saved. Violations raise a
`BusinessRuleError`, which the views turn into a friendly error message on the
form instead of a crash.

---

## 8. How a request flows through the classes

Example: a user saves a new $45 expense.

1. `TransactionCreateView` validates the `TransactionForm` (field validation).
2. The view creates a `TransactionService(user)` object and calls `record(txn)`.
3. The service checks ownership and the category type, then asks the budget's
   policy object `evaluate(45)` (polymorphic: strict, flexible or rollover).
4. The service loads the account (as a `CashAccount`, `BankAccount` or
   `CreditCardAccount`) and calls `apply_change(-45)`, which may raise
   `InsufficientFundsError`.
5. If every check passes, the account and the transaction are saved in one
   database transaction. Any warnings are shown as toast messages.
6. If a check fails, the view adds the error to the form and nothing is saved.

---

## 9. Testing the OOP behaviour

The `tracker/tests/` and `users/tests/` folders contain 149 tests. The ones
that target OOP directly:

- `test_loading_base_account_returns_specialised_subclass` – inheritance and the automatic subclass conversion
- `test_available_funds_differs_per_account_type` – polymorphism
- `test_balance_cannot_be_edited_directly` – encapsulation
- `test_budget_policy_is_abstract`, `test_exporter_is_abstract` – abstraction
- `test_same_call_behaves_differently_per_policy` – polymorphism
- `test_rollover_adds_unspent_money_from_last_month` – inheritance with `super()`
- `test_russian_plural_forms`, `test_singular_and_context_messages` – `MoWriter` output read back by Python's `gettext`

---

## 10. Translation (English and Russian)

The interface is translated with Django's standard tools: `{% translate %}` and
`{% blocktranslate %}` in templates, `gettext` / `gettext_lazy` in Python, and
`LocaleMiddleware` to pick the language. Two design points are worth noting:

- **Our own catalogue classes.** `PoCatalog` parses `django.po` into `PoEntry`
  objects, `MoWriter` writes the binary `.mo` file, and `MessageExtractor`
  finds every marked string in the templates and Python code. Each class has
  one job; the `compile_translations` command combines them. A test uses them
  to fail the build when a string has no Russian translation.
- **Translation stays in the right layer.** Business rules still raise
  `BusinessRuleError` with a message, but the message is built with `gettext`
  and named placeholders (`%(account)s`), so the same rule speaks the user's
  language. Shared default categories are stored in English and shown through
  `Category.display_name`, while a user's own category names are never changed.


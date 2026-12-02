"""Domain layer: plain Python classes that hold the business logic.

Keeping these classes outside the views means the rules can be reused and
tested on their own:

* ``policies``   - BudgetPolicy (abstract) and its three implementations
* ``services``   - TransactionService, the single entry point for money changes
* ``reports``    - MonthlySummary used by the dashboard
* ``exporters``  - TransactionExporter (abstract), CsvExporter, JsonExporter
* ``exceptions`` - BusinessRuleError hierarchy
"""

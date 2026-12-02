"""Budget policies: abstraction and polymorphism."""

from django.test import TestCase

from tracker.domain.policies import (
    BudgetPolicy,
    RolloverPolicy,
    StrictPolicy,
    WarningPolicy,
    policy_for,
)
from tracker.models import Budget

from .helpers import D, TrackerTestMixin


class PolicyAbstractionTests(TrackerTestMixin, TestCase):
    def test_budget_policy_is_abstract(self):
        with self.assertRaises(TypeError):
            BudgetPolicy(None)  # cannot create an abstract class

    def test_factory_returns_matching_policy_class(self):
        for code, cls in [("strict", StrictPolicy), ("warning", WarningPolicy), ("rollover", RolloverPolicy)]:
            budget = Budget(owner=self.user, category=self.groceries, month=self.month, limit=D("1"), policy=code)
            self.assertIsInstance(policy_for(budget), cls)
            self.assertIsInstance(policy_for(budget), BudgetPolicy)


class PolicyBehaviourTests(TrackerTestMixin, TestCase):
    def test_same_call_behaves_differently_per_policy(self):
        """Polymorphism: evaluate() gives different answers for the same overspend."""
        strict = self.make_budget(100, Budget.Policy.STRICT)
        flexible = self.make_budget(100, Budget.Policy.WARNING, category=self.eating_out)

        strict_decision = strict.get_policy().evaluate(D("150"))
        flexible_decision = flexible.get_policy().evaluate(D("150"))

        self.assertFalse(strict_decision.allowed)
        self.assertEqual(strict_decision.level, "blocked")
        self.assertTrue(flexible_decision.allowed)
        self.assertEqual(flexible_decision.level, "warning")
        self.assertIn("over", flexible_decision.message)

    def test_under_limit_is_ok(self):
        decision = self.make_budget(100, Budget.Policy.STRICT).get_policy().evaluate(D("10"))
        self.assertEqual((decision.allowed, decision.level), (True, "ok"))

    def test_warning_given_at_80_percent(self):
        decision = self.make_budget(100, Budget.Policy.STRICT).get_policy().evaluate(D("80"))
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.level, "warning")

    def test_already_counted_amount_is_ignored_when_editing(self):
        budget = self.make_budget(100, Budget.Policy.STRICT)
        self.record("90")
        budget = Budget.objects.get(pk=budget.pk)
        # Editing the 90 expense to 95 must not count the old 90 twice.
        self.assertTrue(budget.get_policy().evaluate(D("95"), already_counted=D("90")).allowed)

    def test_rollover_adds_unspent_money_from_last_month(self):
        self.make_budget(100, Budget.Policy.ROLLOVER, month=self.previous_month())
        self.record("40", day=self.previous_month())
        current = self.make_budget(100, Budget.Policy.ROLLOVER)

        self.assertEqual(current.allowance, D("160.00"))     # 100 + 60 unspent
        self.assertEqual(current.carried_over, D("60.00"))
        self.assertTrue(current.get_policy().evaluate(D("150")).allowed)

    def test_rollover_without_previous_budget_uses_limit(self):
        self.assertEqual(self.make_budget(100, Budget.Policy.ROLLOVER).allowance, D("100.00"))

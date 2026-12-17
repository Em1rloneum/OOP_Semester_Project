"""Create demo users and realistic sample data.

    python manage.py seed_demo

Creates:
* ``admin`` / ``admin12345`` - administrator (staff + superuser)
* ``demo``  / ``demo12345``  - regular user with 4 months of transactions

All transactions go through ``TransactionService``, so balances and budget
rules are exactly the same as when a user enters them in the app.
"""

import random
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction as db_transaction
from django.utils import timezone

from tracker.domain.exceptions import BusinessRuleError
from tracker.domain.reports import shift_month
from tracker.domain.services import TransactionService
from tracker.models import (
    Account,
    BankAccount,
    Budget,
    CashAccount,
    Category,
    CreditCardAccount,
    Tag,
    Transaction,
    set_user_base_currency,
)

User = get_user_model()

EXPENSES = [
    # (category, description choices, min, max, times per month)
    ("Groceries", ["Supermarket", "Weekly groceries", "Farmers market", "Bakery"], 18, 75, 6),
    ("Eating Out", ["Lunch with friends", "Pizza night", "Coffee", "Burger place"], 6, 45, 5),
    ("Transport", ["Metro card top-up", "Taxi", "Bus ticket", "Fuel"], 3, 40, 4),
    ("Utilities", ["Electricity bill", "Internet", "Mobile plan"], 20, 60, 2),
    ("Entertainment", ["Cinema", "Streaming subscription", "Concert ticket", "Video game"], 8, 55, 2),
    ("Shopping", ["New shoes", "T-shirt", "Phone case", "Backpack"], 15, 80, 1),
    ("Health", ["Pharmacy", "Gym membership"], 10, 40, 1),
    ("Education", ["Course books", "Online course"], 12, 50, 1),
]


class Command(BaseCommand):
    help = "Create demo users (admin / demo) with sample accounts, budgets and transactions."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete the demo user's data first.")

    @db_transaction.atomic
    def handle(self, *args, **options):
        random.seed(42)
        admin = self._user("admin", "admin12345", "Admin", is_staff=True)
        demo = self._user("demo", "demo12345", "Alex")

        if options["reset"] or not Transaction.objects.filter(owner=demo).exists():
            Transaction.objects.filter(owner=demo).delete()
            Budget.objects.filter(owner=demo).delete()
            demo.account_set.all().delete()
            Tag.objects.filter(owner=demo).delete()
            self._seed(demo)
            self.stdout.write(self.style.SUCCESS("Sample data created for 'demo'."))
        else:
            self.stdout.write("Demo data already exists (use --reset to recreate it).")

        self.stdout.write(self.style.SUCCESS("Log in as admin / admin12345 or demo / demo12345"))
        return None

    def _user(self, username, password, first_name, is_staff=False):
        user, created = User.objects.get_or_create(
            username=username,
            defaults={"first_name": first_name, "email": f"{username}@example.com"},
        )
        if created:
            user.set_password(password)
            user.is_staff = is_staff
            user.is_superuser = is_staff
            user.save()
            set_user_base_currency(user, Account.Currency.USD)
        return user

    def _seed(self, user):
        cat = {c.name: c for c in Category.objects.filter(owner__isnull=True)}
        wallet = CashAccount.objects.create(owner=user, name="Wallet", balance=Decimal("150.00"))
        bank = BankAccount.objects.create(
            owner=user, name="Main bank", balance=Decimal("1200.00"), credit_limit=Decimal("300.00")
        )
        card = CreditCardAccount.objects.create(owner=user, name="Visa card", credit_limit=Decimal("1500.00"))
        Category.objects.get_or_create(owner=user, name="Pets", kind="expense", defaults={"icon": "paw", "color": "#B45309"})

        tags = {name: Tag.objects.create(owner=user, name=name) for name in ("work", "travel", "friends", "subscription")}
        service = TransactionService(user)
        today = timezone.localdate()
        first_month = shift_month(today.replace(day=1), -3)

        for offset in range(4):
            month = shift_month(first_month, offset)
            last_day = today if offset == 3 else shift_month(month, 1) - timedelta(days=1)

            # Budgets for this month
            for name, limit, policy in [
                ("Groceries", "320", Budget.Policy.WARNING),
                ("Eating Out", "150", Budget.Policy.STRICT),
                ("Entertainment", "90", Budget.Policy.ROLLOVER),
                ("Transport", "120", Budget.Policy.WARNING),
            ]:
                Budget.objects.create(owner=user, category=cat[name], month=month, limit=Decimal(limit), policy=policy)

            # Income first so accounts have money
            self._add(service, user, bank, cat["Salary"], "Monthly salary", Decimal("2400.00"), month, "income")
            if offset % 2 == 0:
                self._add(service, user, bank, cat["Freelance"], "Website project", Decimal("380.00"),
                          month + timedelta(days=9), "income", [tags["work"]])
            self._add(service, user, bank, cat["Rent & Housing"], "Rent", Decimal("850.00"), month + timedelta(days=1), "expense")
            self._add(service, user, wallet, cat["Other Income"], "ATM withdrawal to wallet", Decimal("120.00"),
                      month + timedelta(days=2), "income")

            for name, descriptions, low, high, times in EXPENSES:
                for _ in range(times):
                    day = month + timedelta(days=random.randint(0, max(0, (last_day - month).days)))
                    if day > today:
                        continue
                    amount = Decimal(random.randint(low * 100, high * 100)) / 100
                    account = random.choice([bank, bank, card, wallet])
                    extra = []
                    if name == "Eating Out" and random.random() < .4:
                        extra = [tags["friends"]]
                    if name == "Entertainment" and "subscription" in descriptions[1].lower():
                        extra = [tags["subscription"]]
                    if name == "Transport" and random.random() < .2:
                        extra = [tags["travel"]]
                    self._add(service, user, account, cat[name], random.choice(descriptions), amount, day, "expense", extra)

            # Pay off part of the credit card from the bank (shown as card income)
            self._add(service, user, card, cat["Other Income"], "Credit card payment", Decimal("120.00"),
                      min(month + timedelta(days=25), today), "income")

    def _add(self, service, user, account, category, description, amount, day, kind, tags=None):
        account.refresh_from_db()
        txn = Transaction(
            owner=user, account=account, category=category, kind=kind,
            amount=amount, date=min(day, timezone.localdate()), description=description,
        )
        try:
            service.record(txn, tags=tags or [])
        except BusinessRuleError:
            # A strict budget or account limit said no – exactly like in the app.
            pass

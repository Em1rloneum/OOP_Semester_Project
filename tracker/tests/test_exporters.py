"""Exporters: one abstract interface, several implementations."""

import csv
import io
import json

from django.test import TestCase

from tracker.domain.exporters import CsvExporter, JsonExporter, TransactionExporter, exporter_for
from tracker.models import Account, Transaction

from .helpers import TrackerTestMixin


class ExporterTests(TrackerTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        lunch = self.make_txn("9.99", description="Lunch")
        lunch.budget_reason = "Lunch with a visitor"
        self.service.record(lunch)
        self.transactions = Transaction.objects.filter(owner=self.user)

    def test_exporter_is_abstract(self):
        with self.assertRaises(TypeError):
            TransactionExporter([])

    def test_each_exporter_renders_its_own_format(self):
        csv_rows = list(csv.DictReader(io.StringIO(CsvExporter(self.transactions).render())))
        json_rows = json.loads(JsonExporter(self.transactions).render())["transactions"]
        self.assertEqual(csv_rows[0]["description"], "Lunch")
        for row in (csv_rows[0], json_rows[0]):
            self.assertEqual(row["budget_reason"], "Lunch with a visitor")
        self.assertEqual(csv_rows[0]["currency"], "USD")
        self.assertEqual(json_rows[0]["currency"], "USD")
        self.assertEqual(json_rows[0]["amount"], "-9.99")

    def test_factory_and_response(self):
        exporter = exporter_for("json", self.transactions)
        self.assertIsInstance(exporter, JsonExporter)
        response = exporter.as_response()
        self.assertIn('filename="transactions-', response["Content-Disposition"])
        with self.assertRaises(ValueError):
            exporter_for("xml", self.transactions)

    def test_export_formats_currency_minor_units(self):
        jpy = Account.objects.create(
            owner=self.user,
            name="Yen",
            kind=Account.Kind.BANK,
            currency=Account.Currency.JPY,
            balance="100",
        )
        txn = self.record("1", account=jpy, description="Yen expense")
        rows = json.loads(JsonExporter([txn]).render())["transactions"]

        self.assertEqual(rows[0]["currency"], "JPY")
        self.assertEqual(rows[0]["amount"], "-1")

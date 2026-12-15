"""Exporting transactions: abstraction + polymorphism.

``TransactionExporter`` defines *what* an export does (collect rows, build a
download response). Each subclass only decides *how* the rows are written.
"""

import csv
import io
import json
from abc import ABC, abstractmethod

from django.http import HttpResponse
from django.utils import timezone

from .formatting import currency_decimal_places

class TransactionExporter(ABC):
    content_type: str = "text/plain"
    extension: str = "txt"
    columns = (
        "date",
        "description",
        "type",
        "category",
        "account",
        "currency",
        "amount",
        "original_currency",
        "original_amount",
        "exchange_rate",
        "tags",
        "note",
        "budget_reason",
    )

    def __init__(self, transactions):
        self._transactions = transactions

    def rows(self) -> list[dict]:
        rows = []
        for txn in self._transactions:
            orig_currency = txn.original_currency if txn.is_converted else ""
            orig_amount = (
                f"{txn.signed_original_amount:.{currency_decimal_places(txn.original_currency)}f}"
                if txn.is_converted
                else ""
            )
            rate = f"{txn.exchange_rate:.8f}".rstrip("0").rstrip(".") if txn.is_converted and txn.exchange_rate else ""
            rows.append(
                {
                    "date": txn.date.isoformat(),
                    "description": txn.description,
                    "type": txn.get_kind_display(),
                    "category": txn.category.name,
                    "account": txn.account.name,
                    "currency": txn.account.currency,
                    "amount": f"{txn.signed_amount:.{currency_decimal_places(txn.account.currency)}f}",
                    "original_currency": orig_currency,
                    "original_amount": orig_amount,
                    "exchange_rate": rate,
                    "tags": ", ".join(tag.name for tag in txn.tags.all()),
                    "note": txn.note,
                    "budget_reason": txn.budget_reason,
                }
            )
        return rows

    @abstractmethod
    def render(self) -> str:
        """Return the exported file contents as text."""

    def filename(self) -> str:
        return f"transactions-{timezone.localdate():%Y-%m-%d}.{self.extension}"

    def as_response(self) -> HttpResponse:
        response = HttpResponse(self.render(), content_type=self.content_type)
        response["Content-Disposition"] = f'attachment; filename="{self.filename()}"'
        return response


class CsvExporter(TransactionExporter):
    content_type = "text/csv"
    extension = "csv"

    def render(self) -> str:
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=self.columns)
        writer.writeheader()
        writer.writerows(self.rows())
        return buffer.getvalue()


class JsonExporter(TransactionExporter):
    content_type = "application/json"
    extension = "json"

    def render(self) -> str:
        return json.dumps({"transactions": self.rows()}, indent=2, ensure_ascii=False)


EXPORTERS: dict[str, type[TransactionExporter]] = {
    exporter.extension: exporter for exporter in (CsvExporter, JsonExporter)
}


def exporter_for(fmt: str, transactions) -> TransactionExporter:
    try:
        return EXPORTERS[fmt](transactions)
    except KeyError as exc:
        raise ValueError(f"Unknown export format: {fmt}") from exc

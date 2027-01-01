import csv
from decimal import Decimal
import io

from app.models import InvoiceRecord

BOM = "\ufeff"  # Excel needs this to read UTF-8 (umlauts) correctly
DANGEROUS_START = ("=", "+", "-", "@", "\t", "\r")

HEADER = [
    "ID",
    "Lieferant",
    "Rechnungsnummer",
    "Rechnungsdatum",
    "Fälligkeitsdatum",
    "Netto",
    "MwSt.-Satz (%)",
    "MwSt.",
    "Brutto",
    "Währung",
    "IBAN",
    "USt-IdNr.",
    "Freigegeben am",
]


def safe_text(value: str | None) -> str:
    """Stop spreadsheet formula injection.

    Text that starts with = + - @ can run as a formula in Excel. A leading
    apostrophe makes Excel treat it as plain text.
    """
    if value is None:
        return ""
    if value.lstrip()[:1] in DANGEROUS_START or value[:1] in DANGEROUS_START:
        return "'" + value
    return value


def german_number(value: Decimal | None) -> str:
    if value is None:
        return ""
    return f"{value.normalize():f}".replace(".", ",")


def german_money(value: Decimal | None) -> str:
    if value is None:
        return ""
    return f"{value:.2f}".replace(".", ",")


def german_date(value) -> str:
    return "" if value is None else value.strftime("%d.%m.%Y")


def build_csv(records: list[InvoiceRecord]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(HEADER)
    for record in records:
        writer.writerow(
            [
                record.id,
                safe_text(record.supplier_name),
                safe_text(record.invoice_number),
                german_date(record.invoice_date),
                german_date(record.due_date),
                german_money(record.net_amount),
                german_number(record.vat_rate),
                german_money(record.vat_amount),
                german_money(record.gross_amount),
                safe_text(record.currency),
                safe_text(record.iban),
                safe_text(record.vat_id),
                german_date(record.approved_at),
            ]
        )
    return BOM + buffer.getvalue()

from decimal import ROUND_HALF_UP, Decimal

from app.schemas import InvoiceData

CENT = Decimal("0.01")
ALLOWED_VAT_RATES = {Decimal("0"), Decimal("7"), Decimal("19")}

REQUIRED_FIELDS = (
    "supplier_name",
    "invoice_number",
    "invoice_date",
    "net_amount",
    "vat_amount",
    "gross_amount",
)

LOW_CONFIDENCE_ISSUES = {
    *(f"missing_{name}" for name in REQUIRED_FIELDS),
    "invalid_iban",
    "total_mismatch",
    "vat_mismatch",
    "line_items_mismatch",
    "non_positive_amount",
    "duplicate_file",
    "duplicate_invoice",
}


def is_valid_iban(value: str) -> bool:
    cleaned = value.replace(" ", "").upper()
    if not (15 <= len(cleaned) <= 34):
        return False
    if cleaned.startswith("DE") and len(cleaned) != 22:
        return False
    if not (cleaned.isalnum() and cleaned.isascii()):
        return False
    if not (cleaned[:2].isalpha() and cleaned[2:4].isdigit()):
        return False

    rearranged = cleaned[4:] + cleaned[:4]
    digits = "".join(
        str(ord(ch) - 55) if ch.isalpha() else ch for ch in rearranged
    )
    return int(digits) % 97 == 1


def _is_missing(value: object) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def find_issues(invoice: InvoiceData) -> list[str]:
    issues = [
        f"missing_{name}"
        for name in REQUIRED_FIELDS
        if _is_missing(getattr(invoice, name))
    ]

    net, vat = invoice.net_amount, invoice.vat_amount
    gross, rate = invoice.gross_amount, invoice.vat_rate

    if (
        (gross is not None and gross <= 0)
        or (net is not None and net < 0)
        or (vat is not None and vat < 0)
    ):
        issues.append("non_positive_amount")

    if net is not None and vat is not None and gross is not None:
        if abs(net + vat - gross) > CENT:
            issues.append("total_mismatch")

    if net is not None and vat is not None and rate is not None:
        expected = (net * rate / 100).quantize(CENT, rounding=ROUND_HALF_UP)
        if abs(expected - vat) > CENT:
            issues.append("vat_mismatch")

    if rate is not None and rate not in ALLOWED_VAT_RATES:
        issues.append("unusual_vat_rate")

    if (
        invoice.line_items
        and net is not None
        and all(item.total_price is not None for item in invoice.line_items)
    ):
        items_sum = sum(
            (item.total_price for item in invoice.line_items if item.total_price is not None),
            Decimal("0.00"),
        )
        if abs(items_sum - net) > CENT:
            issues.append("line_items_mismatch")

    if invoice.invoice_date and invoice.due_date:
        if invoice.due_date < invoice.invoice_date:
            issues.append("due_before_invoice_date")

    if _is_missing(invoice.iban):
        issues.append("missing_iban")
    elif invoice.iban is not None and not is_valid_iban(invoice.iban):
        issues.append("invalid_iban")

    if _is_missing(invoice.currency):
        issues.append("missing_currency")
    elif invoice.currency is not None and invoice.currency.strip().upper() != "EUR":
        issues.append("non_eur_currency")

    return issues


def compute_confidence(issues: list[str]) -> str:
    if not issues:
        return "high"
    for issue in issues:
        if issue in LOW_CONFIDENCE_ISSUES or issue.startswith("invalid_"):
            return "low"
    return "medium"

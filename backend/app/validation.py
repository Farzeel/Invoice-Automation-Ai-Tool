from decimal import ROUND_HALF_UP, Decimal

from app.schemas import InvoiceData

CENT = Decimal("0.01")
REQUIRED_FIELDS = (
    "supplier_name", "invoice_number", "invoice_date",
    "net_amount", "vat_amount", "gross_amount",
)


def find_issues(invoice: InvoiceData) -> list[str]:
    issues = [
        f"missing_{name}"
        for name in REQUIRED_FIELDS
        if getattr(invoice, name) is None
    ]

    net, vat = invoice.net_amount, invoice.vat_amount
    gross, rate = invoice.gross_amount, invoice.vat_rate

    if net is not None and vat is not None and gross is not None:
        if abs(net + vat - gross) > CENT:
            issues.append("total_mismatch")

    if net is not None and vat is not None and rate is not None:
        expected = (net * rate / 100).quantize(CENT, rounding=ROUND_HALF_UP)
        if abs(expected - vat) > CENT:
            issues.append("vat_mismatch")

    if invoice.invoice_date and invoice.due_date:
        if invoice.due_date < invoice.invoice_date:
            issues.append("due_before_invoice_date")

    return issues
import pytest
from pydantic import ValidationError

from app.schemas import InvoiceData
from app.validation import find_issues


def make_invoice(**changes) -> InvoiceData:
    data = {
        "supplier_name": "Muster GmbH",
        "invoice_number": "RE-2026-001",
        "invoice_date": "2026-12-01",
        "due_date": "2026-12-15",
        "net_amount": "1000.00",
        "vat_rate": "19",
        "vat_amount": "190.00",
        "gross_amount": "1190.00",
        "currency": "EUR",
        "iban": None,
        "vat_id": None,
        "line_items": [],
    }
    return InvoiceData.model_validate(data | changes)


@pytest.mark.parametrize(
    "changes, expected",
    [
        ({}, []),
        ({"gross_amount": "1190.01"}, []),
        ({"gross_amount": "1200.00"}, ["total_mismatch"]),
        ({"vat_amount": "70.00", "gross_amount": "1070.00"}, ["vat_mismatch"]),
        ({"supplier_name": None}, ["missing_supplier_name"]),
        ({"due_date": "2026-11-01"}, ["due_before_invoice_date"]),
    ],
)
def test_find_issues(changes, expected):
    assert find_issues(make_invoice(**changes)) == expected


@pytest.mark.parametrize(
    "changes",
    [
        {"net_amount": "abc"},
        {"net_amount": "1.234,56"},
        {"net_amount": "10.999"},
        {"invoice_date": "31.12.2026"},
    ],
)
def test_invalid_data_is_rejected(changes):
    with pytest.raises(ValidationError):
        make_invoice(**changes)
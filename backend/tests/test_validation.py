from pydantic import ValidationError
import pytest

from app.extraction import parse_extracted_invoice
from app.schemas import InvoiceData
from app.validation import compute_confidence, find_issues, is_valid_iban

VALID_IBAN = "DE88000000009030148007"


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
        "iban": VALID_IBAN,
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
        ({"iban": None}, ["missing_iban"]),
        ({"iban": "DE00000000009030148007"}, ["invalid_iban"]),
        ({"vat_rate": "25", "vat_amount": "250.00", "gross_amount": "1250.00"}, ["unusual_vat_rate"]),
        ({"currency": "USD"}, ["non_eur_currency"]),
        ({"currency": None}, ["missing_currency"]),
        (
            {"net_amount": "0.00", "vat_amount": "0.00", "gross_amount": "0.00"},
            ["non_positive_amount"],
        ),
        (
            {
                "line_items": [
                    {
                        "description": "Posten",
                        "quantity": "1",
                        "unit_price": "500.00",
                        "total_price": "500.00",
                    }
                ]
            },
            ["line_items_mismatch"],
        ),
    ],
)
def test_find_issues(changes, expected):
    assert find_issues(make_invoice(**changes)) == expected


def test_iban_checksum_validation():
    assert is_valid_iban(VALID_IBAN) is True
    assert is_valid_iban("DE88 0000 0000 9030 1480 07") is True
    assert is_valid_iban("DE89000000009030148007") is False
    assert is_valid_iban("DE881234") is False
    assert is_valid_iban("not-an-iban") is False


def test_compute_confidence():
    assert compute_confidence([]) == "high"
    assert compute_confidence(["missing_iban"]) == "medium"
    assert compute_confidence(["possible_duplicate"]) == "medium"
    assert compute_confidence(["total_mismatch"]) == "low"
    assert compute_confidence(["invalid_net_amount"]) == "low"
    assert compute_confidence(["duplicate_invoice"]) == "low"


def test_parse_extracted_invoice_recovers_valid_fields():
    raw = {
        "supplier_name": "Muster GmbH",
        "invoice_number": "RE-100",
        "invoice_date": "31.12.2026",  # wrong date format from AI
        "due_date": None,
        "net_amount": "1.234,56",  # wrong number format from AI
        "vat_rate": "19",
        "vat_amount": "190.00",
        "gross_amount": "1190.00",
        "currency": "EUR",
        "iban": VALID_IBAN,
        "vat_id": None,
        "line_items": [
            {
                "description": "Beratung",
                "quantity": "two",  # invalid quantity
                "unit_price": "100.00",
                "total_price": "200.00",
            }
        ],
    }
    invoice, parse_issues = parse_extracted_invoice(raw)
    assert invoice.supplier_name == "Muster GmbH"
    assert invoice.invoice_date is None
    assert invoice.net_amount is None
    assert invoice.gross_amount is not None
    assert len(invoice.line_items) == 1
    assert invoice.line_items[0].description == "Beratung"
    assert invoice.line_items[0].quantity is None
    assert set(parse_issues) == {
        "invalid_invoice_date",
        "invalid_net_amount",
        "invalid_line_items",
    }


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

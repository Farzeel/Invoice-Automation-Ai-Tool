import json
from decimal import Decimal
from pathlib import Path

from app.evaluation import (
    SCALAR_FIELDS,
    SampleCase,
    compare_invoice,
    evaluate_cases,
    load_cases,
    values_match,
)
from app.schemas import InvoiceData
import evaluate

SAMPLE_ROOT = Path(__file__).resolve().parents[2] / "sample-data"


def make_invoice(**changes) -> InvoiceData:
    base = {
        "supplier_name": "Muster GmbH",
        "invoice_number": "RE-2026-001",
        "invoice_date": "2026-12-01",
        "due_date": None,
        "net_amount": "100.00",
        "vat_rate": "19",
        "vat_amount": "19.00",
        "gross_amount": "119.00",
        "currency": "EUR",
        "iban": "DE88000000009030148007",
        "vat_id": None,
        "line_items": [
            {
                "description": "Beratung",
                "quantity": "2",
                "unit_price": "50.00",
                "total_price": "100.00",
            }
        ],
    }
    return InvoiceData.model_validate(base | changes)


def test_values_match_handles_decimal_and_null():
    assert values_match(Decimal("19"), Decimal("19.00")) is True
    assert values_match(None, None) is True
    assert values_match(None, Decimal("0.00")) is False
    assert values_match(Decimal("10.00"), Decimal("10.01")) is False
    assert values_match("Muster GmbH", " Muster GmbH ") is True


def test_compare_invoice_scores_fields_line_items_and_issues():
    expected = make_invoice(gross_amount="129.00")
    case = SampleCase(
        group="difficult",
        name="invoice_041",
        document_path=Path("invoice_041.pdf"),
        expected_invoice=expected,
        expected_issues=["total_mismatch"],
    )

    # AI copied the wrong gross_amount as printed (correct extraction),
    # and quantity "2.00" should match Decimal("2").
    actual = make_invoice(
        gross_amount="129.00",
        line_items=[
            {
                "description": "Beratung",
                "quantity": "2.00",
                "unit_price": "50.00",
                "total_price": "100.00",
            }
        ],
    )
    result = compare_invoice(case, actual)
    assert result["failed"] is False
    assert result["fields_correct"] == len(SCALAR_FIELDS)
    assert result["line_items_exact"] is True
    assert result["line_items_matched"] == 1
    assert result["issues_match"] is True


def test_score_penalizes_missing_or_extra_line_items():
    expected = make_invoice()
    case = SampleCase(
        group="normal",
        name="invoice_001",
        document_path=Path("invoice_001.pdf"),
        expected_invoice=expected,
        expected_issues=[],
    )
    extra_item = {
        "description": "Versand",
        "quantity": "1",
        "unit_price": "6.90",
        "total_price": "6.90",
    }
    actual = make_invoice(
        line_items=[expected.line_items[0].model_dump(), extra_item]
    )
    result = compare_invoice(case, actual)
    assert result["line_items_exact"] is False
    assert result["line_items_matched"] == 1
    assert result["line_items_total"] == 2


def test_failed_extraction_counts_as_wrong_not_skipped():
    cases = load_cases(SAMPLE_ROOT, groups=("normal",), limit=2)

    call_count = 0

    def flaky_extractor(content: bytes, content_type: str) -> InvoiceData:
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise ValueError("Model returned invalid JSON")
        return cases[0].expected_invoice

    report = evaluate_cases(cases, extractor=flaky_extractor, model_name="test-model")

    assert report["file_count"] == 2
    assert report["failed_count"] == 1
    assert report["overall"]["fields_correct"] == len(SCALAR_FIELDS)
    assert report["overall"]["fields_total"] == 2 * len(SCALAR_FIELDS)
    assert report["overall"]["field_accuracy"] == 50.0
    assert report["overall"]["issues_correct"] == 1
    assert report["overall"]["issues_total"] == 2


def test_load_cases_loads_all_50_files_and_expected_issues():
    cases = load_cases(SAMPLE_ROOT)
    assert len(cases) == 50
    by_name = {c.name: c for c in cases}
    assert by_name["invoice_001"].expected_issues == []
    assert by_name["invoice_041"].expected_issues == ["total_mismatch"]
    assert by_name["invoice_050"].document_path.suffix == ".jpg"


def test_cli_saves_report_with_model_and_date(monkeypatch, tmp_path):
    cases_by_bytes = {
        c.document_path.read_bytes(): c.expected_invoice
        for c in load_cases(SAMPLE_ROOT, groups=("difficult",), limit=2)
    }

    monkeypatch.setattr(
        evaluate,
        "extract_invoice",
        lambda content, kind: cases_by_bytes[content],
    )
    monkeypatch.setenv("OPENAI_MODEL", "gpt-test-eval")

    out_file = tmp_path / "report.json"
    exit_code = evaluate.main(
        ["--group", "difficult", "--limit", "2", "--output", str(out_file)]
    )

    assert exit_code == 0
    saved = json.loads(out_file.read_text(encoding="utf-8"))
    assert saved["model"] == "gpt-test-eval"
    assert "date" in saved
    assert saved["file_count"] == 2
    assert saved["overall"]["field_accuracy"] == 100.0
    assert saved["overall"]["issue_accuracy"] == 100.0

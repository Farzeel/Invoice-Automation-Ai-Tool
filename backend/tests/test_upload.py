from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from app import storage
from app.main import app
from app.models import InvoiceRecord
from app.uploads import MAX_FILE_SIZE

# The database, upload folder and fake AI come from conftest.py
client = TestClient(app)


def upload(content: bytes, name: str = "invoice.pdf"):
    files = {"file": (name, content)}
    return client.post("/api/invoices/upload", files=files)


@pytest.mark.parametrize(
    "content, status",
    [
        (b"%PDF-1.7 test", 200),
        (b"\x89PNG\r\n\x1a\n test", 200),
        (b"\xff\xd8\xff test", 200),
        (b"just text", 415),
        (b"", 415),
        (b"%PDF-" + b"0" * MAX_FILE_SIZE, 413),
    ],
)
def test_upload(content, status):
    assert upload(content).status_code == status


def test_extraction_failure_returns_502_and_stores_nothing(monkeypatch, isolated_env):
    session_factory, uploads_dir, _ = isolated_env

    def fail(content, kind):
        raise ValueError("The model returned no structured data")

    monkeypatch.setattr("app.main.call_openai_extraction", fail)
    assert upload(b"%PDF-1.7 test").status_code == 502

    with session_factory() as db:
        assert db.scalar(select(InvoiceRecord)) is None
    assert not uploads_dir.exists() or list(uploads_dir.iterdir()) == []


def test_invalid_ai_field_goes_to_review_instead_of_502(monkeypatch, isolated_env):
    session_factory, _, raw_sample = isolated_env
    broken = dict(raw_sample) | {"net_amount": "not-a-number"}
    monkeypatch.setattr(
        "app.main.call_openai_extraction",
        lambda content, kind: broken,
    )

    resp = upload(b"%PDF-1.7 broken-field")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "needs_review"
    assert body["confidence"] == "low"
    assert body["invoice"]["supplier_name"] == raw_sample["supplier_name"]
    assert body["invoice"]["net_amount"] is None
    assert "invalid_net_amount" in body["issues"]
    assert "missing_net_amount" in body["issues"]

    with session_factory() as db:
        record = db.get(InvoiceRecord, body["id"])
        assert record is not None
        assert record.raw_ai_output["net_amount"] == "not-a-number"


def test_upload_persists_invoice_raw_output_and_file(isolated_env):
    session_factory, uploads_dir, _ = isolated_env
    pdf_bytes = b"%PDF-1.7 sample bytes"

    response = upload(pdf_bytes, name="rechnung_01.pdf")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "needs_review"
    assert body["confidence"] == "high"
    assert body["duplicate_of_id"] is None
    assert body["filename"] == "rechnung_01.pdf"
    assert body["invoice"]["gross_amount"] == "53.44"
    invoice_id = body["id"]

    fetched = client.get(f"/api/invoices/{invoice_id}")
    assert fetched.status_code == 200
    fetched_body = fetched.json()
    assert fetched_body["id"] == invoice_id
    assert fetched_body["confidence"] == "high"
    assert fetched_body["invoice"]["supplier_name"] == "Probe Gartenbau GbR"
    assert len(fetched_body["invoice"]["line_items"]) == 1

    file_resp = client.get(f"/api/invoices/{invoice_id}/file")
    assert file_resp.status_code == 200
    assert file_resp.content == pdf_bytes

    with session_factory() as db:
        record = db.get(InvoiceRecord, invoice_id)
        assert record is not None
        assert (uploads_dir / record.file_key).exists()
        assert record.raw_ai_output["invoice_number"] == "RE-2026-0001"


def test_duplicate_detection_file_exact_and_possible(monkeypatch, isolated_env):
    _, _, raw_sample = isolated_env

    # First upload
    first = upload(b"%PDF-1.7 original").json()
    first_id = first["id"]
    assert first["duplicate_of_id"] is None
    assert first["issues"] == []

    # 1. Identical file bytes -> duplicate_file (and duplicate_invoice)
    same_file = upload(b"%PDF-1.7 original").json()
    assert same_file["duplicate_of_id"] == first_id
    assert "duplicate_file" in same_file["issues"]
    assert "duplicate_invoice" in same_file["issues"]
    assert same_file["confidence"] == "low"

    # 2. Different file (e.g. JPEG scan), normalised supplier & number match -> duplicate_invoice only
    scanned_variant = dict(raw_sample) | {
        "supplier_name": "  probe gartenbau gbr ",
        "invoice_number": " re-2026-0001 ",
    }
    monkeypatch.setattr(
        "app.main.call_openai_extraction",
        lambda content, kind: scanned_variant,
    )
    rescan = upload(b"\xff\xd8\xff scanned-copy", name="scan.jpg").json()
    assert rescan["duplicate_of_id"] == first_id
    assert "duplicate_file" not in rescan["issues"]
    assert "duplicate_invoice" in rescan["issues"]
    assert rescan["confidence"] == "low"

    # 3. Different/missing invoice number, same supplier + date + gross total -> possible_duplicate
    possible_variant = dict(raw_sample) | {
        "supplier_name": "PROBE GARTENBAU GBR",
        "invoice_number": "RE-OTHER-99",
    }
    monkeypatch.setattr(
        "app.main.call_openai_extraction",
        lambda content, kind: possible_variant,
    )
    possible = upload(b"%PDF-1.7 different-number").json()
    assert possible["duplicate_of_id"] == first_id
    assert possible["issues"] == ["possible_duplicate"]
    assert possible["confidence"] == "medium"


def test_get_missing_invoice_returns_404():
    assert client.get("/api/invoices/9999").status_code == 404
    assert client.get("/api/invoices/9999/file").status_code == 404


def test_storage_rejects_path_traversal():
    with pytest.raises(ValueError):
        storage.read_file("../outside.pdf")

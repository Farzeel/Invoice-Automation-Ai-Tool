from fastapi.testclient import TestClient

from app.main import app
from app.models import InvoiceRecord

# The database, upload folder and fake AI come from conftest.py
client = TestClient(app)


def upload(content: bytes, name: str = "invoice.pdf") -> dict:
    response = client.post("/api/invoices/upload", files={"file": (name, content)})
    assert response.status_code == 200
    return response.json()


def test_list_invoices_newest_first_and_status_filter():
    first = upload(b"%PDF-1.7 one")
    second = upload(b"%PDF-1.7 two")

    listed = client.get("/api/invoices").json()
    assert listed["total"] == 2
    items = listed["items"]
    assert [item["id"] for item in items] == [second["id"], first["id"]]
    assert items[0]["supplier_name"] == "Probe Gartenbau GbR"
    assert items[0]["gross_amount"] == "53.44"

    assert client.get("/api/invoices?status=needs_review").json()["total"] == 2
    assert client.get("/api/invoices?status=approved").json()["total"] == 0


def test_editing_fixes_duplicate_and_keeps_raw_ai_output(isolated_env):
    session_factory, _, _ = isolated_env
    original = upload(b"%PDF-1.7 original")
    copy = upload(b"\xff\xd8\xff scanned copy", name="scan.jpg")
    assert copy["duplicate_of_id"] == original["id"]
    assert "duplicate_invoice" in copy["issues"]
    assert copy["confidence"] == "low"

    # Human notices the AI misread the number and the date, and fixes them
    corrected = copy["invoice"] | {
        "invoice_number": "RE-2026-0008",
        "invoice_date": "2026-05-01",
    }
    response = client.put(f"/api/invoices/{copy['id']}", json=corrected)
    assert response.status_code == 200
    body = response.json()
    assert body["invoice"]["invoice_number"] == "RE-2026-0008"
    assert body["issues"] == []
    assert body["duplicate_of_id"] is None
    assert body["confidence"] == "high"
    assert body["status"] == "needs_review"

    with session_factory() as db:
        record = db.get(InvoiceRecord, copy["id"])
        assert record.invoice_number == "RE-2026-0008"
        # The original AI answer is untouched
        assert record.raw_ai_output["invoice_number"] == "RE-2026-0001"


def test_editing_replaces_line_items_and_revalidates():
    saved = upload(b"%PDF-1.7 items")
    corrected = saved["invoice"] | {
        "gross_amount": "99.00",
        "line_items": [
            {
                "description": "Neuer Posten",
                "quantity": "1",
                "unit_price": "10.00",
                "total_price": "10.00",
            },
            {
                "description": "Zweiter Posten",
                "quantity": "2",
                "unit_price": "5.00",
                "total_price": "10.00",
            },
        ],
    }
    body = client.put(f"/api/invoices/{saved['id']}", json=corrected).json()
    assert [item["description"] for item in body["invoice"]["line_items"]] == [
        "Neuer Posten",
        "Zweiter Posten",
    ]
    assert "total_mismatch" in body["issues"]
    assert "line_items_mismatch" in body["issues"]
    assert body["confidence"] == "low"

    fetched = client.get(f"/api/invoices/{saved['id']}").json()
    assert len(fetched["invoice"]["line_items"]) == 2


def test_editing_original_is_not_flagged_as_duplicate_of_later_upload():
    original = upload(b"%PDF-1.7 original")
    upload(b"\xff\xd8\xff scanned copy", name="scan.jpg")

    response = client.put(f"/api/invoices/{original['id']}", json=original["invoice"])
    assert response.status_code == 200
    body = response.json()
    assert body["issues"] == []
    assert body["duplicate_of_id"] is None


def test_update_rejects_invalid_values_and_missing_invoice():
    saved = upload(b"%PDF-1.7 invalid")
    bad = saved["invoice"] | {"net_amount": "abc"}
    assert client.put(f"/api/invoices/{saved['id']}", json=bad).status_code == 422
    assert client.put("/api/invoices/9999", json=saved["invoice"]).status_code == 404

    # The failed edit changed nothing
    fetched = client.get(f"/api/invoices/{saved['id']}").json()
    assert fetched["invoice"]["net_amount"] == "44.91"


def test_delete_removes_row_and_file_and_unlinks_duplicates(isolated_env):
    session_factory, uploads_dir, _ = isolated_env
    original = upload(b"%PDF-1.7 original")
    copy = upload(b"\xff\xd8\xff scanned copy", name="scan.jpg")

    with session_factory() as db:
        file_key = db.get(InvoiceRecord, original["id"]).file_key
    assert (uploads_dir / file_key).exists()

    assert client.delete(f"/api/invoices/{original['id']}").status_code == 204
    assert client.get(f"/api/invoices/{original['id']}").status_code == 404
    assert not (uploads_dir / file_key).exists()

    # The copy no longer points to a deleted invoice
    assert client.get(f"/api/invoices/{copy['id']}").json()["duplicate_of_id"] is None
    assert client.delete(f"/api/invoices/{original['id']}").status_code == 404

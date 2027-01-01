import csv
import io

from fastapi.testclient import TestClient
import pytest

from app.main import app

client = TestClient(app)


def upload(monkeypatch, raw_sample, content: bytes, **changes) -> dict:
    """Upload a fake invoice whose AI output is the sample plus some changes."""
    raw = dict(raw_sample) | changes
    monkeypatch.setattr("app.main.call_openai_extraction", lambda c, k: raw)
    response = client.post(
        "/api/invoices/upload", files={"file": ("invoice.pdf", content)}
    )
    assert response.status_code == 200
    return response.json()


@pytest.fixture
def three_invoices(monkeypatch, isolated_env):
    raw = isolated_env[2]
    return [
        upload(monkeypatch, raw, b"%PDF-1.7 a", supplier_name="Alpha GmbH",
               invoice_number="A-1", invoice_date="2026-01-10"),
        upload(monkeypatch, raw, b"%PDF-1.7 b", supplier_name="Beta AG",
               invoice_number="B-2", invoice_date="2026-02-10"),
        upload(monkeypatch, raw, b"%PDF-1.7 c", supplier_name="Alpha Bau",
               invoice_number="A-3", invoice_date="2026-03-10"),
    ]


def test_approve_clean_invoice():
    saved = client.post(
        "/api/invoices/upload", files={"file": ("a.pdf", b"%PDF-1.7 clean")}
    ).json()
    assert saved["issues"] == []

    response = client.post(f"/api/invoices/{saved['id']}/approve")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "approved"
    assert body["approved_at"] is not None

    # Approving again changes nothing
    assert client.post(f"/api/invoices/{saved['id']}/approve").status_code == 200


def test_approve_needs_confirmation_when_issues_remain(monkeypatch, isolated_env):
    saved = upload(monkeypatch, isolated_env[2], b"%PDF-1.7 x", iban=None)
    assert saved["issues"] == ["missing_iban"]
    url = f"/api/invoices/{saved['id']}/approve"

    blocked = client.post(url)
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["issues"] == ["missing_iban"]
    assert client.get(f"/api/invoices/{saved['id']}").json()["status"] == "needs_review"

    confirmed = client.post(url, json={"confirm_issues": True})
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "approved"


def test_approve_blocked_when_required_field_is_missing(monkeypatch, isolated_env):
    saved = upload(monkeypatch, isolated_env[2], b"%PDF-1.7 y", supplier_name=None)
    assert "missing_supplier_name" in saved["issues"]

    # Even with confirmation, missing required fields can never be approved
    response = client.post(
        f"/api/invoices/{saved['id']}/approve", json={"confirm_issues": True}
    )
    assert response.status_code == 422
    assert "supplier_name" in response.json()["detail"]["message"]
    assert client.get(f"/api/invoices/{saved['id']}").json()["status"] == "needs_review"
    assert client.post("/api/invoices/9999/approve").status_code == 404


def test_editing_an_approved_invoice_needs_approval_again():
    saved = client.post(
        "/api/invoices/upload", files={"file": ("a.pdf", b"%PDF-1.7 edit")}
    ).json()
    client.post(f"/api/invoices/{saved['id']}/approve")

    edited = client.put(f"/api/invoices/{saved['id']}", json=saved["invoice"]).json()
    assert edited["status"] == "needs_review"
    assert edited["approved_at"] is None


def test_search_filter_and_pagination(three_invoices):
    def ids(query: str) -> list[int]:
        response = client.get(f"/api/invoices?{query}")
        assert response.status_code == 200
        return [item["id"] for item in response.json()["items"]]

    a1, b2, a3 = (invoice["id"] for invoice in three_invoices)

    assert ids("q=alpha") == [a3, a1]  # supplier, case-insensitive
    assert ids("q=b-2") == [b2]  # invoice number
    assert ids("q=%25") == []  # a literal % is not a wildcard
    assert ids("date_from=2026-02-01") == [a3, b2]
    assert ids("date_from=2026-02-01&date_to=2026-02-28") == [b2]
    assert ids("status=approved") == []

    page = client.get("/api/invoices?page=2&page_size=2").json()
    assert page["total"] == 3
    assert page["page"] == 2
    assert [item["id"] for item in page["items"]] == [a1]

    assert client.get("/api/invoices?status=nonsense").status_code == 422
    assert client.get("/api/invoices?page=0").status_code == 422


def parse_export(response) -> list[list[str]]:
    text = response.content.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(text), delimiter=";"))


def test_csv_export_contains_only_approved_invoices(three_invoices):
    first, second, _ = three_invoices
    client.post(f"/api/invoices/{first['id']}/approve")

    response = client.get("/api/invoices/export.csv")
    assert response.status_code == 200
    assert response.content.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM for Excel
    assert "attachment" in response.headers["content-disposition"]
    assert response.headers["content-type"].startswith("text/csv")

    rows = parse_export(response)
    assert rows[0][1] == "Lieferant"
    assert len(rows) == 2  # header + the one approved invoice
    row = rows[1]
    assert row[0] == str(first["id"])
    assert row[1] == "Alpha GmbH"
    assert row[3] == "10.01.2026"  # German date
    assert row[5] == "44,91"  # decimal comma
    assert row[6] == "19"
    assert row[8] == "53,44"
    assert row[9] == "EUR"

    assert len(parse_export(client.get("/api/invoices/export.csv?q=nobody"))) == 1


def test_csv_export_neutralises_formula_injection(monkeypatch, isolated_env):
    evil = upload(
        monkeypatch,
        isolated_env[2],
        b"%PDF-1.7 evil",
        supplier_name="=HYPERLINK(\"http://evil\",\"x\")",
        invoice_number="@SUM(1+1)",
        iban="+49123",
        vat_id="-2+3",
    )
    client.post(f"/api/invoices/{evil['id']}/approve", json={"confirm_issues": True})

    row = parse_export(client.get("/api/invoices/export.csv"))[1]
    assert row[1].startswith("'=")
    assert row[2] == "'@SUM(1+1)"
    assert row[10] == "'+49123"
    assert row[11] == "'-2+3"

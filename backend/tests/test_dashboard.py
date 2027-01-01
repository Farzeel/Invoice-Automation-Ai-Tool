import json

from fastapi.testclient import TestClient
import pytest

from app.dashboard import latest_evaluation
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def empty_eval_dir(monkeypatch, tmp_path):
    folder = tmp_path / "eval_results"
    monkeypatch.setenv("EVAL_RESULTS_DIR", str(folder))
    return folder


def upload(monkeypatch, raw_sample, content: bytes, **changes) -> dict:
    raw = dict(raw_sample) | changes
    monkeypatch.setattr("app.main.call_openai_extraction", lambda c, k: raw)
    response = client.post(
        "/api/invoices/upload", files={"file": ("invoice.pdf", content)}
    )
    assert response.status_code == 200
    return response.json()


def test_empty_dashboard():
    body = client.get("/api/dashboard").json()
    assert body["processed"] == 0
    assert body["approved_totals"] == []
    assert body["evaluation"] is None
    assert body["human_corrections"]["correction_rate"] is None


def test_dashboard_counts_totals_and_human_corrections(monkeypatch, isolated_env):
    raw = isolated_env[2]
    first = upload(monkeypatch, raw, b"%PDF-1.7 a", supplier_name="Alpha GmbH",
                   invoice_number="A-1", invoice_date="2026-01-10")
    second = upload(monkeypatch, raw, b"%PDF-1.7 b", supplier_name="Beta AG",
                    invoice_number="B-2", invoice_date="2026-02-10")
    # Identical file to the first one -> counted as a duplicate, never approved
    upload(monkeypatch, raw, b"%PDF-1.7 a", supplier_name="Alpha GmbH",
           invoice_number="A-1", invoice_date="2026-01-10")

    # A reviewer fixes one field on the second invoice, then approves both
    fixed = second["invoice"] | {"invoice_number": "B-22"}
    assert client.put(f"/api/invoices/{second['id']}", json=fixed).status_code == 200
    for saved in (first, second):
        assert client.post(f"/api/invoices/{saved['id']}/approve").status_code == 200

    body = client.get("/api/dashboard").json()
    assert body["processed"] == 3
    assert body["approved"] == 2
    assert body["needs_review"] == 1
    assert body["duplicates"] == 1
    assert body["approved_totals"] == [
        {"currency": "EUR", "total": "106.88", "invoice_count": 2}
    ]

    corrections = body["human_corrections"]
    assert corrections["reviewed_invoices"] == 2
    assert corrections["fields_checked"] == 24  # (11 fields + line items) x 2
    assert corrections["fields_changed"] == 1
    assert corrections["correction_rate"] == 4.2


def test_dashboard_shows_latest_valid_evaluation(empty_eval_dir):
    empty_eval_dir.mkdir()

    def report(model: str, accuracy: float) -> str:
        return json.dumps(
            {
                "model": model,
                "date": "2027-01-01T10:00:00Z",
                "file_count": 50,
                "overall": {"field_accuracy": accuracy},
            }
        )

    (empty_eval_dir / "eval_2027-01-01_100000.json").write_text(report("old", 80.0))
    (empty_eval_dir / "eval_2027-01-02_100000.json").write_text(report("new", 91.5))
    body = client.get("/api/dashboard").json()
    assert body["evaluation"]["model"] == "new"
    assert body["evaluation"]["field_accuracy"] == 91.5

    # A broken newest report is skipped, the older valid one is used
    (empty_eval_dir / "eval_2027-01-03_100000.json").write_text("not json")
    assert latest_evaluation(empty_eval_dir).model == "new"
    (empty_eval_dir / "eval_2027-01-02_100000.json").unlink()
    assert latest_evaluation(empty_eval_dir).model == "old"

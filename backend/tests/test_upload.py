import pytest
from fastapi.testclient import TestClient
from pathlib import Path
from app.schemas import InvoiceData

from app.main import app
from app.uploads import MAX_FILE_SIZE

client = TestClient(app)


SAMPLE = Path(__file__).resolve().parents[2] / "sample-data/normal/invoice_001.json"


@pytest.fixture(autouse=True)
def fake_extraction(monkeypatch):
    invoice = InvoiceData.model_validate_json(SAMPLE.read_text(encoding="utf-8"))
    monkeypatch.setattr("app.main.extract_invoice", lambda content, kind: invoice)

def upload(content: bytes):
    files = {"file": ("invoice.pdf", content)}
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

def test_extraction_failure_returns_502(monkeypatch):
    def fail(content, kind):
        raise ValueError("bad AI output")

    monkeypatch.setattr("app.main.extract_invoice", fail)
    assert upload(b"%PDF-1.7 test").status_code == 502
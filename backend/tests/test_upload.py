import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import storage
from app.db import get_db
from app.main import app
from app.models import Base, InvoiceRecord
from app.schemas import InvoiceData
from app.uploads import MAX_FILE_SIZE

client = TestClient(app)

SAMPLE = Path(__file__).resolve().parents[2] / "sample-data/normal/invoice_001.json"


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch, tmp_path):
    uploads_dir = tmp_path / "uploads"
    monkeypatch.setattr(storage, "UPLOADS_DIR", uploads_dir)

    raw_sample = json.loads(SAMPLE.read_text(encoding="utf-8"))
    invoice = InvoiceData.model_validate(raw_sample)
    monkeypatch.setattr(
        "app.main.extract_invoice_with_raw",
        lambda content, kind: (invoice, raw_sample),
    )

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, expire_on_commit=False
    )

    def override_get_db():
        with TestingSessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    yield TestingSessionLocal, uploads_dir
    app.dependency_overrides.clear()
    test_engine.dispose()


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
    session_factory, uploads_dir = isolated_env

    def fail(content, kind):
        raise ValueError("bad AI output")

    monkeypatch.setattr("app.main.extract_invoice_with_raw", fail)
    assert upload(b"%PDF-1.7 test").status_code == 502

    with session_factory() as db:
        assert db.scalar(select(InvoiceRecord)) is None
    assert not uploads_dir.exists() or list(uploads_dir.iterdir()) == []


def test_upload_persists_invoice_raw_output_and_file(isolated_env):
    session_factory, uploads_dir = isolated_env
    pdf_bytes = b"%PDF-1.7 sample bytes"

    response = upload(pdf_bytes, name="rechnung_01.pdf")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "needs_review"
    assert body["filename"] == "rechnung_01.pdf"
    assert body["invoice"]["gross_amount"] == "53.44"
    invoice_id = body["id"]

    # Read back from GET endpoint (simulates fetching after restart)
    fetched = client.get(f"/api/invoices/{invoice_id}")
    assert fetched.status_code == 200
    fetched_body = fetched.json()
    assert fetched_body["id"] == invoice_id
    assert fetched_body["status"] == "needs_review"
    assert fetched_body["invoice"]["supplier_name"] == "Probe Gartenbau GbR"
    assert len(fetched_body["invoice"]["line_items"]) == 1
    assert fetched_body["invoice"]["line_items"][0]["total_price"] == "44.91"

    # Stored file can be downloaded
    file_resp = client.get(f"/api/invoices/{invoice_id}/file")
    assert file_resp.status_code == 200
    assert file_resp.content == pdf_bytes
    assert file_resp.headers["content-type"] == "application/pdf"

    # Database stores file_key and original raw AI output
    with session_factory() as db:
        record = db.get(InvoiceRecord, invoice_id)
        assert record is not None
        assert (uploads_dir / record.file_key).exists()
        assert record.raw_ai_output["invoice_number"] == "RE-2026-0001"


def test_get_missing_invoice_returns_404():
    assert client.get("/api/invoices/9999").status_code == 404
    assert client.get("/api/invoices/9999/file").status_code == 404


def test_storage_rejects_path_traversal():
    with pytest.raises(ValueError):
        storage.read_file("../outside.pdf")

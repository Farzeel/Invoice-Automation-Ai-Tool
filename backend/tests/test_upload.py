import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.uploads import MAX_FILE_SIZE

client = TestClient(app)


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
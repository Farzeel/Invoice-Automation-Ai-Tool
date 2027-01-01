from fastapi.testclient import TestClient
import pytest

from app import storage
from app.main import app
from app.ratelimit import RateLimiter

client = TestClient(app)


class FakeS3:
    """Tiny stand-in for the boto3 S3 client, so tests never touch AWS."""

    class exceptions:
        class NoSuchKey(Exception):
            pass

    def __init__(self):
        self.objects: dict[str, dict] = {}
        self.presign_calls: list[dict] = []

    def put_object(self, *, Bucket, Key, Body, ContentType, ServerSideEncryption):
        self.objects[Key] = {
            "Bucket": Bucket,
            "Body": Body,
            "ContentType": ContentType,
            "ServerSideEncryption": ServerSideEncryption,
        }

    def get_object(self, *, Bucket, Key):
        if Key not in self.objects:
            raise self.exceptions.NoSuchKey()

        class Body:
            def __init__(self, data):
                self.data = data

            def read(self):
                return self.data

        return {"Body": Body(self.objects[Key]["Body"])}

    def delete_object(self, *, Bucket, Key):
        self.objects.pop(Key, None)

    def generate_presigned_url(self, operation, *, Params, ExpiresIn):
        self.presign_calls.append({"op": operation, "params": Params, "expires": ExpiresIn})
        return f"https://{Params['Bucket']}.s3.eu-central-1.amazonaws.com/{Params['Key']}?sig=x"


@pytest.fixture
def s3(monkeypatch):
    fake = FakeS3()
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    monkeypatch.setenv("S3_BUCKET", "belegpilot-test")
    monkeypatch.setattr(storage, "_s3_client", lambda: fake)
    return fake


def test_s3_storage_roundtrip(s3):
    key = storage.save_file(b"%PDF-1.7 data", "application/pdf")
    assert key.endswith(".pdf")
    stored = s3.objects[key]
    assert stored["Bucket"] == "belegpilot-test"
    assert stored["ServerSideEncryption"] == "AES256"

    assert storage.read_file(key) == b"%PDF-1.7 data"
    storage.delete_file(key)
    with pytest.raises(FileNotFoundError):
        storage.read_file(key)


def test_s3_presigned_url_is_short_lived(s3):
    url = storage.get_download_url("abc.pdf", "application/pdf")
    assert url is not None and url.startswith("https://belegpilot-test.s3.")
    assert s3.presign_calls[0]["expires"] == 300
    assert s3.presign_calls[0]["params"]["ResponseContentType"] == "application/pdf"


def test_local_storage_has_no_presigned_url():
    assert storage.get_download_url("abc.pdf", "application/pdf") is None


def test_s3_requires_bucket_name(s3, monkeypatch):
    monkeypatch.delenv("S3_BUCKET")
    with pytest.raises(RuntimeError):
        storage.save_file(b"%PDF-1.7", "application/pdf")


def test_s3_file_endpoint_redirects_to_presigned_url(s3):
    saved = client.post(
        "/api/invoices/upload", files={"file": ("a.pdf", b"%PDF-1.7 cloud")}
    ).json()
    assert len(s3.objects) == 1

    response = client.get(f"/api/invoices/{saved['id']}/file", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"].startswith("https://belegpilot-test.s3.")

    assert client.delete(f"/api/invoices/{saved['id']}").status_code == 204
    assert s3.objects == {}


def test_rate_limiter_window():
    limiter = RateLimiter()
    assert limiter.allow("ip", 2, now=0.0)
    assert limiter.allow("ip", 2, now=1.0)
    assert not limiter.allow("ip", 2, now=2.0)
    assert limiter.allow("other", 2, now=2.0)  # separate budget per client
    assert limiter.allow("ip", 2, now=61.0)  # the window moved on


def test_upload_rate_limit_returns_429(monkeypatch):
    monkeypatch.setenv("UPLOADS_PER_MINUTE", "2")

    def send():
        return client.post(
            "/api/invoices/upload", files={"file": ("a.pdf", b"%PDF-1.7 spam")}
        ).status_code

    assert [send(), send(), send()] == [200, 200, 429]


def test_rate_limit_uses_forwarded_ip_only_behind_trusted_proxy(monkeypatch):
    monkeypatch.setenv("UPLOADS_PER_MINUTE", "1")

    def send(ip: str) -> int:
        return client.post(
            "/api/invoices/upload",
            files={"file": ("a.pdf", b"%PDF-1.7 x")},
            headers={"X-Forwarded-For": ip},
        ).status_code

    # Header ignored by default: both requests share one client address
    assert [send("1.1.1.1"), send("2.2.2.2")] == [200, 429]

    monkeypatch.setenv("TRUST_PROXY_HEADERS", "1")
    from app.ratelimit import upload_limiter

    upload_limiter.reset()
    assert [send("1.1.1.1"), send("2.2.2.2"), send("1.1.1.1")] == [200, 200, 429]

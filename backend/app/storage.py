"""File storage behind one small interface.

STORAGE_BACKEND=local (default) keeps files in backend/uploads/.
STORAGE_BACKEND=s3 keeps them in a private S3 bucket (S3_BUCKET, AWS_REGION).
The rest of the app only uses save_file, read_file, delete_file and
get_download_url, so it does not care where the bytes live.
"""

from functools import lru_cache
import os
from pathlib import Path
import uuid

UPLOADS_DIR = Path(__file__).resolve().parents[1] / "uploads"
PRESIGNED_URL_SECONDS = 300  # short-lived on purpose

EXTENSIONS = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
}


def _use_s3() -> bool:
    return os.getenv("STORAGE_BACKEND", "local").lower() == "s3"


def _bucket() -> str:
    bucket = os.getenv("S3_BUCKET")
    if not bucket:
        raise RuntimeError("S3_BUCKET is not set")
    return bucket


@lru_cache(maxsize=1)
def _s3_client():
    import boto3  # imported here so local development never needs AWS

    return boto3.client("s3", region_name=os.getenv("AWS_REGION", "eu-central-1"))


def _check_key(file_key: str) -> None:
    if not file_key or Path(file_key).name != file_key:
        raise ValueError("Invalid file key")


def _local_path(file_key: str) -> Path:
    _check_key(file_key)
    return UPLOADS_DIR / file_key


def save_file(content: bytes, content_type: str) -> str:
    ext = EXTENSIONS.get(content_type)
    if ext is None:
        raise ValueError(f"Unsupported content type: {content_type}")

    file_key = f"{uuid.uuid4().hex}{ext}"
    if _use_s3():
        _s3_client().put_object(
            Bucket=_bucket(),
            Key=file_key,
            Body=content,
            ContentType=content_type,
            ServerSideEncryption="AES256",
        )
    else:
        UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        _local_path(file_key).write_bytes(content)
    return file_key


def read_file(file_key: str) -> bytes:
    _check_key(file_key)
    if _use_s3():
        client = _s3_client()
        try:
            return client.get_object(Bucket=_bucket(), Key=file_key)["Body"].read()
        except client.exceptions.NoSuchKey as exc:
            raise FileNotFoundError(f"Stored file not found: {file_key}") from exc

    path = _local_path(file_key)
    if not path.exists():
        raise FileNotFoundError(f"Stored file not found: {file_key}")
    return path.read_bytes()


def delete_file(file_key: str) -> None:
    _check_key(file_key)
    if _use_s3():
        _s3_client().delete_object(Bucket=_bucket(), Key=file_key)
    else:
        _local_path(file_key).unlink(missing_ok=True)


def get_download_url(file_key: str, content_type: str) -> str | None:
    """Short-lived presigned URL for S3. Local storage has none (bytes are streamed)."""
    _check_key(file_key)
    if not _use_s3():
        return None
    return _s3_client().generate_presigned_url(
        "get_object",
        Params={
            "Bucket": _bucket(),
            "Key": file_key,
            "ResponseContentType": content_type,
        },
        ExpiresIn=PRESIGNED_URL_SECONDS,
    )

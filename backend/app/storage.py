from pathlib import Path
import uuid

UPLOADS_DIR = Path(__file__).resolve().parents[1] / "uploads"

EXTENSIONS = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
}


def _resolve_safe_path(file_key: str) -> Path:
    if not file_key or Path(file_key).name != file_key:
        raise ValueError("Invalid file key")
    return UPLOADS_DIR / file_key


def save_file(content: bytes, content_type: str) -> str:
    ext = EXTENSIONS.get(content_type)
    if ext is None:
        raise ValueError(f"Unsupported content type: {content_type}")

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    file_key = f"{uuid.uuid4().hex}{ext}"
    (_resolve_safe_path(file_key)).write_bytes(content)
    return file_key


def read_file(file_key: str) -> bytes:
    path = _resolve_safe_path(file_key)
    if not path.exists():
        raise FileNotFoundError(f"Stored file not found: {file_key}")
    return path.read_bytes()


def delete_file(file_key: str) -> None:
    path = _resolve_safe_path(file_key)
    path.unlink(missing_ok=True)

import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import storage
from app.db import get_db
from app.main import app
from app.models import Base
from app.ratelimit import upload_limiter

SAMPLE = Path(__file__).resolve().parents[2] / "sample-data/normal/invoice_001.json"


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch, tmp_path):
    """Every test gets its own SQLite database, upload folder and fake AI."""
    for name in ("STORAGE_BACKEND", "UPLOADS_PER_MINUTE", "TRUST_PROXY_HEADERS"):
        monkeypatch.delenv(name, raising=False)
    upload_limiter.reset()

    uploads_dir = tmp_path / "uploads"
    monkeypatch.setattr(storage, "UPLOADS_DIR", uploads_dir)

    raw_sample = json.loads(SAMPLE.read_text(encoding="utf-8"))
    monkeypatch.setattr(
        "app.main.call_openai_extraction",
        lambda content, kind: dict(raw_sample),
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
    yield TestingSessionLocal, uploads_dir, raw_sample
    app.dependency_overrides.clear()
    test_engine.dispose()

import logging
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Response, UploadFile
from openai import OpenAIError
from pydantic import BaseModel
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select

from app import storage
from app.db import get_db
from app.extraction import extract_invoice_with_raw
from app.models import InvoiceRecord, build_invoice_record
from app.schemas import InvoiceData
from app.uploads import MAX_FILE_SIZE, detect_file_type
from app.validation import find_issues

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
logger = logging.getLogger(__name__)

app = FastAPI(title="BelegPilot API")


class HealthResponse(BaseModel):
    status: str


class InvoiceResponse(BaseModel):
    id: int
    status: str
    filename: str
    invoice: InvoiceData
    issues: list[str]


def _to_response(record: InvoiceRecord) -> InvoiceResponse:
    return InvoiceResponse(
        id=record.id,
        status=record.status,
        filename=record.filename,
        invoice=record.to_invoice_data(),
        issues=record.issues,
    )


@app.get("/api/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.post("/api/invoices/upload")
def upload_invoice(
    file: UploadFile,
    db: Session = Depends(get_db),
) -> InvoiceResponse:
    content = file.file.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(413, "File is larger than 10 MB")

    content_type = detect_file_type(content)
    if content_type is None:
        raise HTTPException(415, "Only PDF, PNG or JPEG files are allowed")

    try:
        invoice, raw_ai_output = extract_invoice_with_raw(content, content_type)
    except (OpenAIError, ValueError):
        logger.exception("Extraction failed")
        raise HTTPException(502, "Could not extract data from this invoice")

    issues = find_issues(invoice)
    filename = file.filename or "unknown"
    file_key = storage.save_file(content, content_type)

    try:
        record = build_invoice_record(
            filename=filename,
            content_type=content_type,
            file_key=file_key,
            invoice=invoice,
            issues=issues,
            raw_ai_output=raw_ai_output,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
    except Exception:
        db.rollback()
        storage.delete_file(file_key)
        raise

    return _to_response(record)


@app.get("/api/invoices/{invoice_id}")
def get_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
) -> InvoiceResponse:
    stmt = (
        select(InvoiceRecord)
        .options(selectinload(InvoiceRecord.line_items))
        .where(InvoiceRecord.id == invoice_id)
    )
    record = db.scalar(stmt)
    if record is None:
        raise HTTPException(404, "Invoice not found")
    return _to_response(record)


@app.get("/api/invoices/{invoice_id}/file")
def get_invoice_file(
    invoice_id: int,
    db: Session = Depends(get_db),
) -> Response:
    record = db.get(InvoiceRecord, invoice_id)
    if record is None:
        raise HTTPException(404, "Invoice not found")
    try:
        content = storage.read_file(record.file_key)
    except FileNotFoundError:
        raise HTTPException(404, "Stored invoice file not found")
    return Response(content=content, media_type=record.content_type)

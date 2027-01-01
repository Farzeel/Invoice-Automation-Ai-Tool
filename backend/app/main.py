from datetime import date, datetime, timezone
from decimal import Decimal
import logging
import os
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from openai import OpenAIError
from pydantic import BaseModel
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app import storage
from app.dashboard import DashboardResponse, build_dashboard
from app.db import get_db
from app.duplicates import compute_file_hash, find_duplicate
from app.export import build_csv
from app.extraction import call_openai_extraction, parse_extracted_invoice
from app.models import InvoiceRecord, apply_invoice_data, build_invoice_record
from app.ratelimit import limit_uploads
from app.schemas import InvoiceData
from app.uploads import MAX_FILE_SIZE, detect_file_type
from app.validation import (
    REQUIRED_FIELDS,
    compute_confidence,
    find_issues,
)

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
logger = logging.getLogger(__name__)

app = FastAPI(title="BelegPilot API")

# In development the Vite proxy makes CORS unnecessary. Set CORS_ORIGINS only
# when the frontend is served from a different origin than the API.
_cors_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
if _cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

Status = Literal["needs_review", "approved"]


class HealthResponse(BaseModel):
    status: str


class InvoiceResponse(BaseModel):
    id: int
    status: str
    confidence: str
    duplicate_of_id: int | None
    approved_at: datetime | None
    filename: str
    content_type: str
    invoice: InvoiceData
    issues: list[str]


class InvoiceSummary(BaseModel):
    id: int
    created_at: datetime
    status: str
    confidence: str
    duplicate_of_id: int | None
    filename: str
    supplier_name: str | None
    invoice_number: str | None
    invoice_date: date | None
    gross_amount: Decimal | None
    currency: str | None
    issues: list[str]


class InvoicePage(BaseModel):
    items: list[InvoiceSummary]
    total: int
    page: int
    page_size: int


class ApproveRequest(BaseModel):
    confirm_issues: bool = False


def _to_response(record: InvoiceRecord) -> InvoiceResponse:
    return InvoiceResponse(
        id=record.id,
        status=record.status,
        confidence=record.confidence,
        duplicate_of_id=record.duplicate_of_id,
        approved_at=record.approved_at,
        filename=record.filename,
        content_type=record.content_type,
        invoice=record.to_invoice_data(),
        issues=record.issues,
    )


def _load_record(db: Session, invoice_id: int) -> InvoiceRecord:
    stmt = (
        select(InvoiceRecord)
        .options(selectinload(InvoiceRecord.line_items))
        .where(InvoiceRecord.id == invoice_id)
    )
    record = db.scalar(stmt)
    if record is None:
        raise HTTPException(404, "Invoice not found")
    return record


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _apply_filters(
    stmt,
    *,
    status: Status | None,
    q: str | None,
    date_from: date | None,
    date_to: date | None,
):
    if status is not None:
        stmt = stmt.where(InvoiceRecord.status == status)
    if q and q.strip():
        pattern = f"%{_escape_like(q.strip())}%"
        stmt = stmt.where(
            or_(
                InvoiceRecord.supplier_name.ilike(pattern, escape="\\"),
                InvoiceRecord.invoice_number.ilike(pattern, escape="\\"),
            )
        )
    if date_from is not None:
        stmt = stmt.where(InvoiceRecord.invoice_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(InvoiceRecord.invoice_date <= date_to)
    return stmt


@app.get("/api/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.post("/api/invoices/upload", dependencies=[Depends(limit_uploads)])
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
        raw_ai_output = call_openai_extraction(content, content_type)
    except (OpenAIError, ValueError):
        logger.exception("Extraction failed")
        raise HTTPException(502, "Could not extract data from this invoice")

    invoice, parse_issues = parse_extracted_invoice(raw_ai_output)
    file_hash = compute_file_hash(content)
    duplicate_issues, duplicate_of_id = find_duplicate(
        db, file_hash=file_hash, invoice=invoice
    )
    issues = list(
        dict.fromkeys([*parse_issues, *find_issues(invoice), *duplicate_issues])
    )
    confidence = compute_confidence(issues)

    filename = file.filename or "unknown"
    file_key = storage.save_file(content, content_type)

    try:
        record = build_invoice_record(
            filename=filename,
            content_type=content_type,
            file_key=file_key,
            file_hash=file_hash,
            invoice=invoice,
            issues=issues,
            confidence=confidence,
            duplicate_of_id=duplicate_of_id,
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


@app.get("/api/invoices")
def list_invoices(
    status: Status | None = None,
    q: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> InvoicePage:
    base = _apply_filters(
        select(InvoiceRecord), status=status, q=q, date_from=date_from, date_to=date_to
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    records = db.scalars(
        base.order_by(InvoiceRecord.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return InvoicePage(
        items=[
            InvoiceSummary(
                id=record.id,
                created_at=record.created_at,
                status=record.status,
                confidence=record.confidence,
                duplicate_of_id=record.duplicate_of_id,
                filename=record.filename,
                supplier_name=record.supplier_name,
                invoice_number=record.invoice_number,
                invoice_date=record.invoice_date,
                gross_amount=record.gross_amount,
                currency=record.currency,
                issues=record.issues,
            )
            for record in records
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


# Fixed paths must be declared before /api/invoices/{invoice_id}.
@app.get("/api/invoices/export.csv")
def export_invoices(
    q: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
) -> Response:
    """CSV of approved invoices only, ready for German Excel."""
    stmt = _apply_filters(
        select(InvoiceRecord),
        status="approved",
        q=q,
        date_from=date_from,
        date_to=date_to,
    ).order_by(InvoiceRecord.invoice_date.asc(), InvoiceRecord.id.asc())
    csv_text = build_csv(list(db.scalars(stmt)))
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="belegpilot_export_{today}.csv"'
        },
    )


@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db)) -> DashboardResponse:
    return build_dashboard(db)


@app.get("/api/invoices/{invoice_id}")
def get_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
) -> InvoiceResponse:
    return _to_response(_load_record(db, invoice_id))


@app.put("/api/invoices/{invoice_id}")
def update_invoice(
    invoice_id: int,
    invoice: InvoiceData,
    db: Session = Depends(get_db),
) -> InvoiceResponse:
    """Save human corrections. Issues, duplicates and confidence are recomputed.

    raw_ai_output is never changed, so the original AI answer stays auditable.
    An approved invoice goes back to needs_review, because the approved data
    changed and a human must confirm it again.
    """
    record = _load_record(db, invoice_id)

    duplicate_issues, duplicate_of_id = find_duplicate(
        db,
        file_hash=record.file_hash,
        invoice=invoice,
        before_id=record.id,
    )
    issues = list(dict.fromkeys([*find_issues(invoice), *duplicate_issues]))

    apply_invoice_data(record, invoice)
    record.issues = issues
    record.confidence = compute_confidence(issues)
    record.duplicate_of_id = duplicate_of_id
    record.status = "needs_review"
    record.approved_at = None

    db.commit()
    db.refresh(record)
    return _to_response(record)


@app.post("/api/invoices/{invoice_id}/approve")
def approve_invoice(
    invoice_id: int,
    body: ApproveRequest | None = None,
    db: Session = Depends(get_db),
) -> InvoiceResponse:
    """Approve an invoice.

    Missing required fields block approval (422). Any other open issue needs
    confirm_issues=true (409 until the user confirms).
    """
    confirm = body.confirm_issues if body else False
    record = _load_record(db, invoice_id)
    if record.status == "approved":
        return _to_response(record)

    required = {f"missing_{name}" for name in REQUIRED_FIELDS}
    missing = [issue for issue in record.issues if issue in required]
    if missing:
        raise HTTPException(
            422,
            {
                "message": "Required fields are missing: "
                + ", ".join(issue.removeprefix("missing_") for issue in missing),
                "missing": missing,
            },
        )

    if record.issues and not confirm:
        raise HTTPException(
            409,
            {
                "message": "This invoice still has open issues. Confirm to approve anyway.",
                "issues": record.issues,
            },
        )

    record.status = "approved"
    record.approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return _to_response(record)


@app.delete("/api/invoices/{invoice_id}", status_code=204)
def delete_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
) -> Response:
    record = _load_record(db, invoice_id)
    file_key = record.file_key

    db.execute(
        update(InvoiceRecord)
        .where(InvoiceRecord.duplicate_of_id == invoice_id)
        .values(duplicate_of_id=None)
    )
    db.delete(record)
    db.commit()

    storage.delete_file(file_key)
    return Response(status_code=204)


@app.get("/api/invoices/{invoice_id}/file", response_model=None)
def get_invoice_file(
    invoice_id: int,
    db: Session = Depends(get_db),
) -> Response:
    record = db.get(InvoiceRecord, invoice_id)
    if record is None:
        raise HTTPException(404, "Invoice not found")

    url = storage.get_download_url(record.file_key, record.content_type)
    if url is not None:
        return RedirectResponse(url, status_code=307)

    try:
        content = storage.read_file(record.file_key)
    except FileNotFoundError:
        raise HTTPException(404, "Stored invoice file not found")
    return Response(content=content, media_type=record.content_type)

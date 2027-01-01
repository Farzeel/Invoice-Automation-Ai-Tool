import hashlib
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import InvoiceRecord
from app.schemas import InvoiceData


def compute_file_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def normalize_supplier(name: str | None) -> str | None:
    if name is None:
        return None
    cleaned = re.sub(r"[^\w]+", " ", name.casefold(), flags=re.UNICODE).strip()
    return cleaned or None


def normalize_invoice_number(number: str | None) -> str | None:
    if number is None:
        return None
    cleaned = re.sub(r"\s+", "", number.strip().casefold())
    return cleaned or None


def find_duplicate(
    db: Session,
    *,
    file_hash: str,
    invoice: InvoiceData,
    before_id: int | None = None,
) -> tuple[list[str], int | None]:
    """Check earlier invoices for file, exact business, or possible duplicates.

    When re-checking a saved invoice, pass its id as before_id so that only
    older invoices count as the original (the original is never flagged as a
    duplicate of a later upload).
    """
    issues: list[str] = []
    duplicate_of_id: int | None = None

    def base_query():
        stmt = select(InvoiceRecord).order_by(InvoiceRecord.id.asc())
        if before_id is not None:
            stmt = stmt.where(InvoiceRecord.id < before_id)
        return stmt

    # 1. Exact file bytes match (catches identical re-uploads only)
    file_match = db.scalar(base_query().where(InvoiceRecord.file_hash == file_hash))
    if file_match is not None:
        issues.append("duplicate_file")
        duplicate_of_id = file_match.id

    norm_supplier = normalize_supplier(invoice.supplier_name)
    norm_number = normalize_invoice_number(invoice.invoice_number)

    # 2. Same normalised supplier and invoice number
    exact_invoice_match: InvoiceRecord | None = None
    if norm_supplier and norm_number:
        candidates = db.scalars(
            base_query().where(InvoiceRecord.invoice_number.is_not(None))
        )
        for existing in candidates:
            if (
                normalize_supplier(existing.supplier_name) == norm_supplier
                and normalize_invoice_number(existing.invoice_number) == norm_number
            ):
                exact_invoice_match = existing
                break

    if exact_invoice_match is not None:
        issues.append("duplicate_invoice")
        if duplicate_of_id is None:
            duplicate_of_id = exact_invoice_match.id
        return issues, duplicate_of_id

    # 3. Possible duplicate: same normalised supplier, invoice date, and gross total
    if (
        norm_supplier
        and invoice.invoice_date is not None
        and invoice.gross_amount is not None
    ):
        candidates = db.scalars(
            base_query().where(
                InvoiceRecord.invoice_date == invoice.invoice_date,
                InvoiceRecord.gross_amount == invoice.gross_amount,
            )
        )
        for existing in candidates:
            if normalize_supplier(existing.supplier_name) == norm_supplier:
                issues.append("possible_duplicate")
                if duplicate_of_id is None:
                    duplicate_of_id = existing.id
                break

    return issues, duplicate_of_id

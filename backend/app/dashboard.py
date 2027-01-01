from decimal import Decimal
import json
import os
from pathlib import Path

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.evaluation import SCALAR_FIELDS, score_line_items, values_match
from app.extraction import parse_extracted_invoice
from app.models import InvoiceRecord

DEFAULT_EVAL_DIR = Path(__file__).resolve().parents[1] / "eval_results"


class CurrencyTotal(BaseModel):
    currency: str
    total: Decimal
    invoice_count: int


class EvaluationSummary(BaseModel):
    """Accuracy of the AI on the synthetic test set (Phase 7 script)."""

    model: str
    date: str
    file_count: int
    field_accuracy: float


class HumanCorrections(BaseModel):
    """How often reviewers changed what the AI read, on approved invoices."""

    reviewed_invoices: int
    fields_checked: int
    fields_changed: int
    correction_rate: float | None


class DashboardResponse(BaseModel):
    processed: int
    needs_review: int
    approved: int
    duplicates: int
    approved_totals: list[CurrencyTotal]
    evaluation: EvaluationSummary | None
    human_corrections: HumanCorrections


def eval_results_dir() -> Path:
    return Path(os.getenv("EVAL_RESULTS_DIR") or DEFAULT_EVAL_DIR)


def latest_evaluation(folder: Path) -> EvaluationSummary | None:
    if not folder.is_dir():
        return None
    for path in sorted(folder.glob("eval_*.json"), reverse=True):
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
            return EvaluationSummary(
                model=report["model"],
                date=report["date"],
                file_count=report["file_count"],
                field_accuracy=report["overall"]["field_accuracy"],
            )
        except (OSError, ValueError, KeyError):
            continue  # skip a broken report and try the next older one
    return None


def _count(db: Session, *conditions) -> int:
    stmt = select(func.count()).select_from(InvoiceRecord)
    for condition in conditions:
        stmt = stmt.where(condition)
    return db.scalar(stmt) or 0


def human_corrections(db: Session) -> HumanCorrections:
    stmt = (
        select(InvoiceRecord)
        .options(selectinload(InvoiceRecord.line_items))
        .where(InvoiceRecord.status == "approved")
    )
    invoices = 0
    checked = 0
    changed = 0
    for record in db.scalars(stmt):
        ai_invoice, _ = parse_extracted_invoice(record.raw_ai_output)
        final = record.to_invoice_data()
        invoices += 1
        for field in SCALAR_FIELDS:
            checked += 1
            if not values_match(getattr(ai_invoice, field), getattr(final, field)):
                changed += 1
        checked += 1  # the line item list counts as one field
        exact, _, _ = score_line_items(ai_invoice.line_items, final.line_items)
        if not exact:
            changed += 1

    rate = round(changed / checked * 100, 1) if checked else None
    return HumanCorrections(
        reviewed_invoices=invoices,
        fields_checked=checked,
        fields_changed=changed,
        correction_rate=rate,
    )


def build_dashboard(db: Session, eval_dir: Path | None = None) -> DashboardResponse:
    totals_stmt = (
        select(
            InvoiceRecord.currency,
            func.sum(InvoiceRecord.gross_amount),
            func.count(),
        )
        .where(InvoiceRecord.status == "approved", InvoiceRecord.gross_amount.is_not(None))
        .group_by(InvoiceRecord.currency)
        .order_by(InvoiceRecord.currency)
    )
    totals = [
        CurrencyTotal(
            currency=currency or "unknown",
            total=Decimal(str(total)).quantize(Decimal("0.01")),
            invoice_count=count,
        )
        for currency, total, count in db.execute(totals_stmt)
    ]

    return DashboardResponse(
        processed=_count(db),
        needs_review=_count(db, InvoiceRecord.status == "needs_review"),
        approved=_count(db, InvoiceRecord.status == "approved"),
        duplicates=_count(db, InvoiceRecord.duplicate_of_id.is_not(None)),
        approved_totals=totals,
        evaluation=latest_evaluation(eval_dir or eval_results_dir()),
        human_corrections=human_corrections(db),
    )

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
from typing import Callable

from openai import OpenAIError

from app.schemas import InvoiceData, LineItem
from app.uploads import detect_file_type
from app.validation import find_issues

GROUPS = ("normal", "scanned", "difficult")
DOCUMENT_EXTENSIONS = (".pdf", ".png", ".jpg", ".jpeg")

SCALAR_FIELDS = (
    "supplier_name",
    "invoice_number",
    "invoice_date",
    "due_date",
    "net_amount",
    "vat_rate",
    "vat_amount",
    "gross_amount",
    "currency",
    "iban",
    "vat_id",
)
LINE_ITEM_FIELDS = ("description", "quantity", "unit_price", "total_price")

Extractor = Callable[[bytes, str], InvoiceData]


@dataclass
class SampleCase:
    group: str
    name: str
    document_path: Path
    expected_invoice: InvoiceData
    expected_issues: list[str]


def values_match(expected: object, actual: object) -> bool:
    if expected is None or actual is None:
        return expected is None and actual is None
    if isinstance(expected, Decimal) and isinstance(actual, Decimal):
        return expected == actual
    if isinstance(expected, str) and isinstance(actual, str):
        return expected.strip() == actual.strip()
    return expected == actual


def line_item_matches(expected: LineItem, actual: LineItem) -> bool:
    return all(
        values_match(getattr(expected, field), getattr(actual, field))
        for field in LINE_ITEM_FIELDS
    )


def score_line_items(
    expected_items: list[LineItem],
    actual_items: list[LineItem] | None,
) -> tuple[bool, int, int]:
    """Return (exact_list_match, matched_items, total_item_slots)."""
    if actual_items is None:
        return False, 0, max(len(expected_items), 1)

    total_slots = max(len(expected_items), len(actual_items))
    matched = sum(
        1
        for exp, act in zip(expected_items, actual_items)
        if line_item_matches(exp, act)
    )
    exact = len(expected_items) == len(actual_items) and matched == total_slots
    return exact, matched, total_slots


def compare_invoice(
    case: SampleCase,
    actual: InvoiceData | None,
    error: str | None = None,
) -> dict:
    """Compare one extracted invoice (or a failed extraction) with ground truth."""
    if actual is None:
        field_matches = {field: False for field in SCALAR_FIELDS}
        mismatches = {
            field: {
                "expected": _serialize(getattr(case.expected_invoice, field)),
                "actual": None,
            }
            for field in SCALAR_FIELDS
        }
        items_exact, items_matched, items_total = score_line_items(
            case.expected_invoice.line_items, None
        )
        actual_issues: list[str] | None = None
        issues_match = False
    else:
        field_matches = {}
        mismatches = {}
        for field in SCALAR_FIELDS:
            exp_val = getattr(case.expected_invoice, field)
            act_val = getattr(actual, field)
            matched = values_match(exp_val, act_val)
            field_matches[field] = matched
            if not matched:
                mismatches[field] = {
                    "expected": _serialize(exp_val),
                    "actual": _serialize(act_val),
                }

        items_exact, items_matched, items_total = score_line_items(
            case.expected_invoice.line_items, actual.line_items
        )
        actual_issues = find_issues(actual)
        issues_match = sorted(actual_issues) == sorted(case.expected_issues)

    return {
        "group": case.group,
        "name": case.name,
        "document": f"{case.group}/{case.document_path.name}",
        "failed": actual is None,
        "error": error,
        "field_matches": field_matches,
        "fields_correct": sum(field_matches.values()),
        "fields_total": len(SCALAR_FIELDS),
        "mismatches": mismatches,
        "line_items_exact": items_exact,
        "line_items_matched": items_matched,
        "line_items_total": items_total,
        "expected_issues": case.expected_issues,
        "actual_issues": actual_issues,
        "issues_match": issues_match,
    }


def load_cases(
    sample_root: Path,
    groups: tuple[str, ...] = GROUPS,
    limit: int | None = None,
) -> list[SampleCase]:
    expected_issues_path = sample_root / "expected_issues.json"
    expected_issues_map = (
        json.loads(expected_issues_path.read_text(encoding="utf-8"))
        if expected_issues_path.exists()
        else {}
    )

    cases: list[SampleCase] = []
    for group in groups:
        folder = sample_root / group
        for truth_path in sorted(folder.glob("*.json")):
            doc_path = _find_document(truth_path)
            expected_invoice = InvoiceData.model_validate_json(
                truth_path.read_text(encoding="utf-8")
            )
            stem = truth_path.stem
            expected_issues = expected_issues_map.get(stem, {}).get("issues", [])
            cases.append(
                SampleCase(
                    group=group,
                    name=stem,
                    document_path=doc_path,
                    expected_invoice=expected_invoice,
                    expected_issues=expected_issues,
                )
            )
            if limit is not None and len(cases) >= limit:
                return cases
    return cases


def evaluate_cases(
    cases: list[SampleCase],
    extractor: Extractor,
    model_name: str,
    on_progress: Callable[[int, int, dict], None] | None = None,
) -> dict:
    file_results: list[dict] = []
    total_cases = len(cases)

    for index, case in enumerate(cases, start=1):
        content = case.document_path.read_bytes()
        content_type = detect_file_type(content)
        if content_type is None:
            result = compare_invoice(case, None, error="Unsupported file signature")
        else:
            try:
                extracted = extractor(content, content_type)
                result = compare_invoice(case, extracted)
            except (OpenAIError, ValueError) as exc:
                result = compare_invoice(
                    case, None, error=f"{type(exc).__name__}: {exc}"[:200]
                )

        file_results.append(result)
        if on_progress is not None:
            on_progress(index, total_cases, result)

    return build_report(file_results, model_name=model_name)


def build_report(file_results: list[dict], model_name: str) -> dict:
    present_groups = [
        g for g in GROUPS if any(r["group"] == g for r in file_results)
    ]

    by_group = {
        group: _summarize_subset([r for r in file_results if r["group"] == group])
        for group in present_groups
    }

    total_files = len(file_results)
    by_field = {}
    for field in SCALAR_FIELDS:
        correct = sum(1 for r in file_results if r["field_matches"][field])
        by_field[field] = {
            "correct": correct,
            "total": total_files,
            "accuracy": _pct(correct, total_files),
        }

    items_exact_count = sum(1 for r in file_results if r["line_items_exact"])
    by_field["line_items"] = {
        "correct": items_exact_count,
        "total": total_files,
        "accuracy": _pct(items_exact_count, total_files),
    }

    return {
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model": model_name,
        "file_count": total_files,
        "failed_count": sum(1 for r in file_results if r["failed"]),
        "overall": _summarize_subset(file_results),
        "by_group": by_group,
        "by_field": by_field,
        "files": file_results,
    }


def _summarize_subset(results: list[dict]) -> dict:
    fields_correct = sum(r["fields_correct"] for r in results)
    fields_total = sum(r["fields_total"] for r in results)
    items_matched = sum(r["line_items_matched"] for r in results)
    items_total = sum(r["line_items_total"] for r in results)
    issues_correct = sum(1 for r in results if r["issues_match"])
    files_total = len(results)
    failed = sum(1 for r in results if r["failed"])

    return {
        "files": files_total,
        "failed": failed,
        "fields_correct": fields_correct,
        "fields_total": fields_total,
        "field_accuracy": _pct(fields_correct, fields_total),
        "line_items_matched": items_matched,
        "line_items_total": items_total,
        "line_item_accuracy": _pct(items_matched, items_total),
        "issues_correct": issues_correct,
        "issues_total": files_total,
        "issue_accuracy": _pct(issues_correct, files_total),
    }


def _find_document(truth_path: Path) -> Path:
    for ext in DOCUMENT_EXTENSIONS:
        candidate = truth_path.with_suffix(ext)
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"No invoice document found for {truth_path}")


def _pct(correct: int, total: int) -> float:
    return round(correct / total * 100, 1) if total else 0.0


def _serialize(value: object) -> str | None:
    return None if value is None else str(value)

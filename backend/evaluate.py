import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv  # noqa: E402

from app.evaluation import GROUPS, evaluate_cases, load_cases  # noqa: E402
from app.extraction import extract_invoice  # noqa: E402

SAMPLE_ROOT = BACKEND_DIR.parent / "sample-data"
RESULTS_DIR = BACKEND_DIR / "eval_results"


def print_progress(index: int, total: int, result: dict) -> None:
    if result["failed"]:
        status = f"FAILED ({result['error']})"
    else:
        fields = f"{result['fields_correct']}/{result['fields_total']} fields"
        items = f"{result['line_items_matched']}/{result['line_items_total']} items"
        issues = "issues OK" if result["issues_match"] else "issues MISMATCH"
        perfect = (
            result["fields_correct"] == result["fields_total"]
            and result["line_items_exact"]
            and result["issues_match"]
        )
        label = "OK" if perfect else "MISMATCH"
        status = f"{label} ({fields}, {items}, {issues})"
    print(f"[{index}/{total}] {result['document']} ... {status}", flush=True)


def format_report(report: dict) -> str:
    lines = [
        "",
        "=== Evaluation Summary ===",
        f"Date:  {report['date']}",
        f"Model: {report['model']}",
        f"Files: {report['file_count']} (failed extractions: {report['failed_count']})",
        "",
        "Accuracy by group:",
    ]

    for name, stats in [*report["by_group"].items(), ("OVERALL", report["overall"])]:
        fields = (
            f"{stats['fields_correct']}/{stats['fields_total']} "
            f"({stats['field_accuracy']:.1f}%)"
        )
        items = (
            f"{stats['line_items_matched']}/{stats['line_items_total']} "
            f"({stats['line_item_accuracy']:.1f}%)"
        )
        issues = (
            f"{stats['issues_correct']}/{stats['issues_total']} "
            f"({stats['issue_accuracy']:.1f}%)"
        )
        lines.append(
            f"  {name:<9} : fields {fields:<18} | items {items:<16} | issues {issues}"
        )

    lines.append("")
    lines.append("Accuracy by field:")
    for field, stats in report["by_field"].items():
        score = f"{stats['correct']}/{stats['total']} ({stats['accuracy']:.1f}%)"
        suffix = " (exact list match)" if field == "line_items" else ""
        lines.append(f"  {field:<15} : {score}{suffix}")

    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate invoice extraction against sample-data ground truth."
    )
    parser.add_argument(
        "--group",
        choices=("all", *GROUPS),
        default="all",
        help="Run all groups or only one group (default: all).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of files to evaluate (saves API cost during testing).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Path for the JSON report (default: backend/eval_results/eval_<timestamp>.json).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    load_dotenv(BACKEND_DIR / ".env")
    args = parse_args(argv)

    if args.limit is not None and args.limit < 1:
        raise SystemExit("--limit must be at least 1")

    selected_groups = GROUPS if args.group == "all" else (args.group,)
    cases = load_cases(SAMPLE_ROOT, groups=selected_groups, limit=args.limit)
    model_name = os.getenv("OPENAI_MODEL", "gpt-6-luna")

    report = evaluate_cases(
        cases,
        extractor=extract_invoice,
        model_name=model_name,
        on_progress=print_progress,
    )

    output_path = args.output
    if output_path is None:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        output_path = RESULTS_DIR / f"eval_{timestamp}.json"
    else:
        output_path.parent.mkdir(parents=True, exist_ok=True)

    output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(format_report(report))
    print(f"\nSaved report to: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

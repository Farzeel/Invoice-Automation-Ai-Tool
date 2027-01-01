from pathlib import Path

from app.schemas import InvoiceData
from app.validation import find_issues

FOLDER = Path(__file__).resolve().parents[2] / "sample-data" / "normal"


def test_normal_ground_truth_is_valid():
    files = sorted(FOLDER.glob("*.json"))
    assert len(files) == 30
    for path in files:
        data = InvoiceData.model_validate_json(path.read_text(encoding="utf-8"))
        assert find_issues(data) == [], path.name
        assert path.with_suffix(".pdf").exists(), path.name
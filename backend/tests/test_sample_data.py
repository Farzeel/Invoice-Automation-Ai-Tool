from pathlib import Path
import json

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

def test_challenge_ground_truth_matches_expected_issues():
    root = FOLDER.parent
    expected = json.loads((root / "expected_issues.json").read_text(encoding="utf-8"))
    assert len(list((root / "scanned").glob("*.json"))) == 10
    assert len(expected) == 10
    for name, case in expected.items():
        path = root / "difficult" / f"{name}.json"
        data = InvoiceData.model_validate_json(path.read_text(encoding="utf-8"))
        assert find_issues(data) == case["issues"], name
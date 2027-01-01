import json
import random
import tempfile
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageFilter

from generate_invoices import ROOT, InvoiceData, draw_pdf, make_data, money

SCANNED = ROOT / "scanned"
DIFFICULT = ROOT / "difficult"


def save_truth(data: InvoiceData, path: Path) -> None:
    path.with_suffix(".json").write_text(data.model_dump_json(indent=2), encoding="utf-8")


def save_scan(data: InvoiceData, path: Path, rng: random.Random) -> None:
    """Draw a PDF, turn it into an image and make it look scanned."""
    with tempfile.TemporaryDirectory() as folder:
        pdf_path = Path(folder) / "page.pdf"
        draw_pdf(data, pdf_path)
        document = pdfium.PdfDocument(str(pdf_path))
        image = document[0].render(scale=150 / 72).to_pil().convert("L")
        document.close()

    image = image.rotate(rng.uniform(-2.5, 2.5), fillcolor=255, expand=True)
    image = image.filter(ImageFilter.GaussianBlur(rng.uniform(0.4, 0.9)))
    noise = Image.frombytes("L", image.size, rng.randbytes(image.width * image.height))
    image = Image.blend(image, noise, 0.12)
    image.save(path.with_suffix(".jpg"), quality=50)


def change(data: InvoiceData, **values) -> InvoiceData:
    return InvoiceData.model_validate(data.model_dump() | values)


def load_normal(number: int) -> InvoiceData:
    path = ROOT / "normal" / f"invoice_{number:03d}.json"
    return InvoiceData.model_validate_json(path.read_text(encoding="utf-8"))


def main() -> None:
    random.seed(7)
    rng = random.Random(7)
    SCANNED.mkdir(exist_ok=True)
    DIFFICULT.mkdir(exist_ok=True)

    for index in range(31, 41):
        data = make_data(index)
        path = SCANNED / f"invoice_{index:03d}"
        save_scan(data, path, rng)
        save_truth(data, path)

    expected = {}

    def add(index, data, issues, scan=False, duplicate_of=None, vat_lines=None):
        name = f"invoice_{index:03d}"
        path = DIFFICULT / name
        if scan:
            save_scan(data, path, rng)
        else:
            draw_pdf(data, path.with_suffix(".pdf"), vat_lines)
        save_truth(data, path)
        expected[name] = {"issues": issues, "duplicate_of": duplicate_of}

    # Wrong total
    d = make_data(41)
    add(41, change(d, gross_amount=d.gross_amount + 10), ["total_mismatch"])
    # Wrong VAT amount (the total matches the wrong VAT)
    d = make_data(42)
    vat = d.vat_amount + 5
    add(42, change(d, vat_amount=vat, gross_amount=d.net_amount + vat), ["vat_mismatch"])
    # Due date before invoice date
    d = make_data(43)
    add(43, change(d, due_date=d.invoice_date - timedelta(days=10)),
        ["due_before_invoice_date"])
    # Missing fields
    add(44, change(make_data(44), invoice_number=None), ["missing_invoice_number"])
    add(45, change(make_data(45), invoice_date=None, due_date=None),
        ["missing_invoice_date"])
    add(46, change(make_data(46), iban=None, vat_id=None), [])

    # Two VAT rates on one invoice
    items = [
        {"description": "Fachbuch", "quantity": 2, "unit_price": "20.00", "total_price": "40.00"},
        {"description": "Toner schwarz", "quantity": 1, "unit_price": "59.90", "total_price": "59.90"},
    ]
    low = money(Decimal("40.00") * 7 / 100)
    high = money(Decimal("59.90") * 19 / 100)
    net = Decimal("99.90")
    mixed = change(make_data(47), line_items=items, net_amount=net, vat_rate=None,
                   vat_amount=low + high, gross_amount=net + low + high)
    add(47, mixed, [], vat_lines=[
        ("MwSt. 7 %", low), ("MwSt. 19 %", high), ("MwSt. gesamt", low + high),
    ])

    # Duplicates of earlier invoices
    add(48, load_normal(1), [], duplicate_of="normal/invoice_001")
    add(49, load_normal(2), [], scan=True, duplicate_of="normal/invoice_002")
    # Scanned and wrong total
    d = make_data(50)
    add(50, change(d, gross_amount=d.gross_amount - 1), ["total_mismatch"], scan=True)

    (ROOT / "expected_issues.json").write_text(
        json.dumps(expected, indent=2), encoding="utf-8"
    )
    print("Created 10 scanned and 10 difficult invoices")


if __name__ == "__main__":
    main()
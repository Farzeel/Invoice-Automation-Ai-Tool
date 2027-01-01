import random
import sys
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent
sys.path.append(str(ROOT.parent / "backend"))

from app.schemas import InvoiceData  # noqa: E402

OUTPUT = ROOT / "normal"
SUPPLIERS = [
    "Beispiel Bürobedarf GmbH", "Muster IT-Service UG", "Testwerk Elektro GmbH",
    "Demo Druckerei e.K.", "Fiktiv Logistik AG", "Probe Gartenbau GbR",
]
PRODUCTS = [
    ("Druckerpapier A4", "4.99"), ("Toner schwarz", "59.90"),
    ("Beratung (Stunde)", "95.00"), ("Versandkosten", "6.90"),
    ("Wartung Netzwerk", "180.00"), ("Büroklammern", "1.29"),
]
NUMBER_LABELS = ["Rechnungsnummer", "Rechnungs-Nr.", "Beleg-Nr."]


def money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def german_money(value: Decimal) -> str:
    text = f"{value:,.2f}"  # 1,234.56
    return text.translate(str.maketrans(",.", ".,")) + " €"


def german_date(value: date) -> str:
    return value.strftime("%d.%m.%Y")


def fake_iban() -> str:
    # Bank code 00000000 marks it as fake; the check digits are still valid.
    bban = "00000000" + f"{random.randrange(10**10):010d}"
    check = 98 - int(bban + "131400") % 97  # "DE00" written as digits
    return f"DE{check:02d}{bban}"


def make_data(index: int) -> InvoiceData:
    items = []
    for description, price in random.sample(PRODUCTS, random.randint(1, 4)):
        quantity = Decimal(random.randint(1, 20))
        unit_price = Decimal(price)
        items.append({
            "description": description,
            "quantity": quantity,
            "unit_price": unit_price,
            "total_price": money(quantity * unit_price),
        })

    net = sum(item["total_price"] for item in items)
    rate = Decimal(random.choice(["19", "19", "7"]))  # test data only
    vat = money(net * rate / 100)
    invoice_date = date(2026, 1, 1) + timedelta(days=random.randrange(350))
    due_days = random.choice([None, 7, 14, 30])

    return InvoiceData.model_validate({
        "supplier_name": random.choice(SUPPLIERS),
        "invoice_number": f"RE-2026-{index:04d}",
        "invoice_date": invoice_date,
        "due_date": invoice_date + timedelta(days=due_days) if due_days else None,
        "net_amount": net,
        "vat_rate": rate,
        "vat_amount": vat,
        "gross_amount": net + vat,
        "currency": "EUR",
        "iban": fake_iban(),
        "vat_id": random.choice([None, f"DE{random.randrange(10**9):09d}"]),
        "line_items": items,
    })


def draw_pdf(
    data: InvoiceData,
    path: Path,
    vat_lines: list[tuple[str, Decimal]] | None = None,
) -> None:
    pdf = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    y = 790

    def line(text: str, x: int = 50, gap: int = 18, font: str = "Helvetica") -> None:
        nonlocal y
        pdf.setFont(font, 11)
        pdf.drawString(x, y, text)
        y -= gap

    # Two header positions, so not every invoice looks the same
    header_x = random.choice([50, 330])
    line(data.supplier_name, header_x, font="Helvetica-Bold")
    if data.vat_id:
        line(f"USt-IdNr.: {data.vat_id}", header_x)
    y -= 20
    line("RECHNUNG", font="Helvetica-Bold", gap=25)
    if data.invoice_number:
        line(f"{random.choice(NUMBER_LABELS)}: {data.invoice_number}")
    if data.invoice_date:
        line(f"Rechnungsdatum: {german_date(data.invoice_date)}")
    if data.due_date:
        line(f"Zahlbar bis: {german_date(data.due_date)}")
    y -= 20

    def row(cells: list[str], font: str = "Helvetica") -> None:
        nonlocal y
        pdf.setFont(font, 10)
        pdf.drawString(50, y, cells[0])
        for x, text in zip([330, 430, 540], cells[1:]):
            pdf.drawRightString(x, y, text)
        y -= 18

    row(["Beschreibung", "Menge", "Einzelpreis", "Gesamt"], "Helvetica-Bold")
    for item in data.line_items:
        row([
            item.description,
            str(item.quantity),
            german_money(item.unit_price),
            german_money(item.total_price),
        ])

    y -= 15
    line(f"Nettobetrag: {german_money(data.net_amount)}", 330)
    for label, amount in vat_lines or [(f"MwSt. {data.vat_rate} %", data.vat_amount)]:
        line(f"{label}: {german_money(amount)}", 330)
    line(f"Gesamtbetrag: {german_money(data.gross_amount)}", 330, font="Helvetica-Bold")
    y -= 30
    if data.iban:
        iban = " ".join(data.iban[i:i + 4] for i in range(0, len(data.iban), 4))
        line(f"IBAN: {iban}")
    line("Synthetische Testdaten - keine echte Rechnung", gap=0)
    pdf.save()


def main() -> None:
    random.seed(42)  # same files on every run
    OUTPUT.mkdir(exist_ok=True)
    for index in range(1, 31):
        data = make_data(index)
        path = OUTPUT / f"invoice_{index:03d}.pdf"
        draw_pdf(data, path)
        path.with_suffix(".json").write_text(
            data.model_dump_json(indent=2), encoding="utf-8"
        )
    print(f"Created 30 invoices in {OUTPUT}")


if __name__ == "__main__":
    main()
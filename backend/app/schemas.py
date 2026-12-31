from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Money = Annotated[Decimal, Field(max_digits=12, decimal_places=2)]


class LineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str
    quantity: Decimal | None
    unit_price: Decimal | None
    total_price: Money | None


class InvoiceData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_name: str | None
    invoice_number: str | None
    invoice_date: date | None
    due_date: date | None
    net_amount: Money | None
    vat_rate: Decimal | None  # percent, for example 19
    vat_amount: Money | None
    gross_amount: Money | None
    currency: str | None
    iban: str | None
    vat_id: str | None
    line_items: list[LineItem]
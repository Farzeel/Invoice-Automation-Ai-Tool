from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.schemas import InvoiceData, LineItem


class Base(DeclarativeBase):
    pass


class InvoiceRecord(Base):
    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    status: Mapped[str] = mapped_column(String(32), default="needs_review")
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(64))
    file_key: Mapped[str] = mapped_column(String(255), unique=True)

    supplier_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    invoice_number: Mapped[str | None] = mapped_column(String(128), nullable=True)
    invoice_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    net_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    vat_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    vat_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    gross_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)

    currency: Mapped[str | None] = mapped_column(String(16), nullable=True)
    iban: Mapped[str | None] = mapped_column(String(64), nullable=True)
    vat_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    issues: Mapped[list[str]] = mapped_column(JSON, default=list)
    raw_ai_output: Mapped[dict] = mapped_column(JSON)

    line_items: Mapped[list["LineItemRecord"]] = relationship(
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="LineItemRecord.position",
    )

    def to_invoice_data(self) -> InvoiceData:
        return InvoiceData(
            supplier_name=self.supplier_name,
            invoice_number=self.invoice_number,
            invoice_date=self.invoice_date,
            due_date=self.due_date,
            net_amount=self.net_amount,
            vat_rate=self.vat_rate,
            vat_amount=self.vat_amount,
            gross_amount=self.gross_amount,
            currency=self.currency,
            iban=self.iban,
            vat_id=self.vat_id,
            line_items=[
                LineItem(
                    description=item.description,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    total_price=item.total_price,
                )
                for item in self.line_items
            ],
        )


class LineItemRecord(Base):
    __tablename__ = "line_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"),
        index=True,
    )
    position: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    total_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)

    invoice: Mapped[InvoiceRecord] = relationship(back_populates="line_items")


def build_invoice_record(
    *,
    filename: str,
    content_type: str,
    file_key: str,
    invoice: InvoiceData,
    issues: list[str],
    raw_ai_output: dict,
) -> InvoiceRecord:
    return InvoiceRecord(
        status="needs_review",
        filename=filename,
        content_type=content_type,
        file_key=file_key,
        supplier_name=invoice.supplier_name,
        invoice_number=invoice.invoice_number,
        invoice_date=invoice.invoice_date,
        due_date=invoice.due_date,
        net_amount=invoice.net_amount,
        vat_rate=invoice.vat_rate,
        vat_amount=invoice.vat_amount,
        gross_amount=invoice.gross_amount,
        currency=invoice.currency,
        iban=invoice.iban,
        vat_id=invoice.vat_id,
        issues=issues,
        raw_ai_output=raw_ai_output,
        line_items=[
            LineItemRecord(
                position=index,
                description=item.description,
                quantity=item.quantity,
                unit_price=item.unit_price,
                total_price=item.total_price,
            )
            for index, item in enumerate(invoice.line_items)
        ],
    )

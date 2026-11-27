from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from financelab.db.session import Base

PROVENANCE_VALUES = "('SOURCED', 'CALCULATED', 'ESTIMATED', 'ASSUMPTION')"


class Price(Base):
    """One closing price for one instrument on one date, from one source."""

    __tablename__ = "prices"
    __table_args__ = (
        UniqueConstraint("symbol", "price_date", "source", name="uq_prices_symbol_date_source",
                         postgresql_nulls_not_distinct=True),
        CheckConstraint("close > 0", name="ck_prices_close_positive"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="ck_prices_currency_iso"),
        CheckConstraint(f"provenance IN {PROVENANCE_VALUES}", name="ck_prices_provenance"),
        CheckConstraint("provenance <> 'SOURCED' OR (source IS NOT NULL AND source <> '')", name="ck_prices_sourced_has_source"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32))
    price_date: Mapped[date]
    # Numeric stores exact decimals; reads back as Decimal, never float
    close: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    currency: Mapped[str] = mapped_column(String(3))
    provenance: Mapped[str] = mapped_column(String(10))
    source: Mapped[str | None] = mapped_column(String(200))  # required when SOURCED
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

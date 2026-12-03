from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, UniqueConstraint, func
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


class Company(Base):
    """One SEC filer. Metadata from EDGAR's submissions file."""

    __tablename__ = "companies"

    cik: Mapped[str] = mapped_column(String(10), primary_key=True)  # zero-padded, e.g. "0000320193"
    ticker: Mapped[str] = mapped_column(String(16), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    sic: Mapped[str | None] = mapped_column(String(4))  # industry code; 6000-6199 = banks (refused)
    fiscal_year_end: Mapped[str | None] = mapped_column(String(4))  # MMDD
    source: Mapped[str] = mapped_column(String(300))
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FinancialFact(Base):
    """One reported XBRL fact from one filing, stored raw. Picking the right one per year happens in core."""

    __tablename__ = "financial_facts"
    __table_args__ = (
        UniqueConstraint("cik", "taxonomy", "concept", "unit", "period_start", "period_end", "accession",
                         name="uq_facts_identity", postgresql_nulls_not_distinct=True),
        CheckConstraint(f"provenance IN {PROVENANCE_VALUES}", name="ck_facts_provenance"),
        CheckConstraint("provenance <> 'SOURCED' OR (source IS NOT NULL AND source <> '')", name="ck_facts_sourced_has_source"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    cik: Mapped[str] = mapped_column(ForeignKey("companies.cik"))
    taxonomy: Mapped[str] = mapped_column(String(16))  # "us-gaap" or "dei"
    concept: Mapped[str] = mapped_column(String(200))  # e.g. "OperatingIncomeLoss"
    unit: Mapped[str] = mapped_column(String(16))  # "USD", "shares", "USD/shares"
    period_start: Mapped[date | None]  # None for balance-sheet (point-in-time) facts
    period_end: Mapped[date]
    fiscal_year: Mapped[int | None]  # fiscal year of the FILING, not of the period: don't key on it
    fiscal_period: Mapped[str | None] = mapped_column(String(4))
    form: Mapped[str] = mapped_column(String(16))
    accession: Mapped[str] = mapped_column(String(32))  # SEC filing id
    filed: Mapped[date]
    value: Mapped[Decimal] = mapped_column(Numeric(28, 6))
    provenance: Mapped[str] = mapped_column(String(10))
    source: Mapped[str | None] = mapped_column(String(300))
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Rate(Base):
    """One observation of a rate series, as a fraction (0.041 = 4.1%)."""

    __tablename__ = "rates"
    __table_args__ = (
        UniqueConstraint("series", "rate_date", "source", name="uq_rates_series_date_source",
                         postgresql_nulls_not_distinct=True),
        CheckConstraint(f"provenance IN {PROVENANCE_VALUES}", name="ck_rates_provenance"),
        CheckConstraint("provenance <> 'SOURCED' OR (source IS NOT NULL AND source <> '')", name="ck_rates_sourced_has_source"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    series: Mapped[str] = mapped_column(String(16))  # e.g. "UST10Y"
    rate_date: Mapped[date]
    value: Mapped[Decimal] = mapped_column(Numeric(12, 8))
    provenance: Mapped[str] = mapped_column(String(10))
    source: Mapped[str | None] = mapped_column(String(200))
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MacroObservation(Base):
    """One value of an official statistic for one period, e.g. the Dutch CPI for October 2026.

    `unit` says how to read `value` (an index like '2025=100', or 'fraction' for rates such as inflation),
    so an index level is never mistaken for a percentage. CBS sometimes changes a base year: the unit shows it.
    """

    __tablename__ = "macro_observations"
    __table_args__ = (
        UniqueConstraint("series", "period", "source", name="uq_macro_series_period_source",
                         postgresql_nulls_not_distinct=True),
        CheckConstraint(f"provenance IN {PROVENANCE_VALUES}", name="ck_macro_provenance"),
        CheckConstraint("provenance <> 'SOURCED' OR (source IS NOT NULL AND source <> '')", name="ck_macro_sourced_has_source"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    series: Mapped[str] = mapped_column(String(32))  # e.g. "NL_CPI"
    period: Mapped[date]  # first day of the period (a month here)
    value: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    unit: Mapped[str] = mapped_column(String(32))
    provenance: Mapped[str] = mapped_column(String(10))
    source: Mapped[str | None] = mapped_column(String(200))
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

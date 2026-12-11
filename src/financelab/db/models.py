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
    """One listed company: a SEC filer (keyed by CIK) or an EU ESEF filer (keyed by LEI)."""

    __tablename__ = "companies"
    __table_args__ = (
        CheckConstraint("id_scheme IN ('CIK', 'LEI')", name="ck_companies_id_scheme"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="ck_companies_currency_iso"),
    )

    # CIK zero-padded to 10 ("0000320193") or a 20-character LEI ("724500TEM53I0U077B74")
    company_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    id_scheme: Mapped[str] = mapped_column(String(3))  # "CIK" (SEC EDGAR) or "LEI" (ESEF)
    currency: Mapped[str] = mapped_column(String(3))  # the currency its statements are reported in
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
        UniqueConstraint("company_id", "taxonomy", "concept", "unit", "period_start", "period_end", "accession",
                         name="uq_facts_identity", postgresql_nulls_not_distinct=True),
        CheckConstraint(f"provenance IN {PROVENANCE_VALUES}", name="ck_facts_provenance"),
        CheckConstraint("provenance <> 'SOURCED' OR (source IS NOT NULL AND source <> '')", name="ck_facts_sourced_has_source"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.company_id"))
    taxonomy: Mapped[str] = mapped_column(String(16))  # "us-gaap", "dei" or "ifrs-full"
    concept: Mapped[str] = mapped_column(String(200))  # e.g. "OperatingIncomeLoss"
    unit: Mapped[str] = mapped_column(String(16))  # "USD", "shares", "USD/shares"
    period_start: Mapped[date | None]  # None for balance-sheet (point-in-time) facts
    period_end: Mapped[date]
    fiscal_year: Mapped[int | None]  # fiscal year of the FILING, not of the period: don't key on it
    fiscal_period: Mapped[str | None] = mapped_column(String(4))
    form: Mapped[str] = mapped_column(String(16))
    accession: Mapped[str] = mapped_column(String(64))  # SEC accession number or ESEF filing id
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


class ImportRun(Base):
    """One load from an external source: what was loaded, when, how many rows, and whether it worked.

    `rows` and `added` are None when the loader doesn't count them (never 0, which would claim nothing came in).
    """

    __tablename__ = "import_runs"
    __table_args__ = (CheckConstraint("status IN ('ok', 'failed')", name="ck_import_runs_status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset: Mapped[str] = mapped_column(String(200))  # e.g. "ECB euro AAA yield curve", "SEC EDGAR AAPL"
    status: Mapped[str] = mapped_column(String(10))
    rows: Mapped[int | None]  # rows received from the source (new or already stored)
    added: Mapped[int | None]  # rows that were new, when the loader can tell
    error: Mapped[str | None] = mapped_column(String(500))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

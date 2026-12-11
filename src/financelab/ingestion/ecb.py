"""Load ECB Data Portal series: the euro AAA yield curve, the deposit facility rate, SPF inflation expectations
and the daily euro reference rates in USD and GBP.

Usage:  python -m financelab.ingestion.ecb
Each series loads on its own, so one failure (the API often answers 503) doesn't stop the others.
Values are stored as published, percent turned into a fraction; the AAA yield stays continuously compounded,
and converting it for a DCF is a separate, visible CALCULATED step.
"""

import csv
import io
import sys
from collections.abc import Callable
from datetime import date
from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from financelab.db.models import MacroObservation, Rate
from financelab.ingestion.audit import attempt
from financelab.providers import ecb

HISTORY_YEARS = 2


def curve_series(maturity: str) -> str:
    """'10Y' -> 'EA_AAA10Y_CC'; CC = continuous compounding, so nobody mistakes it for an annual yield."""
    return f"EA_AAA{maturity}_CC"


def curve_source(maturity: str) -> str:
    return (f"Source: ECB statistics, euro area AAA yield curve {maturity.lower()} spot rate "
            "(Svensson, continuous compounding)")


EUR_RATE_SERIES = curve_series("10Y")  # the euro risk-free rate in a DCF

DFR_SERIES = "ECB_DFR"
DFR_SOURCE = f"Source: ECB statistics, deposit facility rate ({ecb.DFR_KEY}), dates of change"
DFR_START = "1999-01-01"  # the whole history: one row per decision, a few dozen rows

FX_NAMES = {"USD": "US dollars", "GBP": "pounds sterling"}  # the currencies stored companies report or trade in


def fx_daily_series(ccy: str) -> str:
    return f"EUR{ccy}_DAILY"


def fx_daily_source(ccy: str) -> str:
    return f"Source: ECB statistics, euro reference rate, {FX_NAMES[ccy]} per euro ({ecb.fx_key(ccy)}), daily"


FX_DAILY_SERIES, FX_DAILY_SOURCE = fx_daily_series("USD"), fx_daily_source("USD")
FX_DAILY_YEARS = 6  # as far back as the stored weekly prices go

LONG_RATE_GEOS = {"NL": "Netherlands", "U2": "euro area"}
LONG_RATE_START = "2015-01"


def long_rate_series(geo: str) -> str:
    return f"{geo}_LTIR10Y"  # stored under the first day of the month


def long_rate_source(geo: str) -> str:
    return (f"Source: ECB statistics, long-term interest rate for convergence purposes, {LONG_RATE_GEOS[geo]} "
            f"({ecb.LONG_RATE_KEY.format(geo=geo)}), monthly average")


SPF_SERIES = "EA_SPF_HICP_"  # + the horizon: a target year ("2027") or "LT" (longer term)
SPF_SOURCE = "Source: ECB statistics, Survey of Professional Forecasters, HICP inflation, average point forecast"


def _period(text: str) -> date:
    """ECB TIME_PERIOD as a date: '2026-09-16' stays a day; '2026-Q4' and '2026-11' become the period's first day."""
    if "-Q" in text:
        year, quarter = text.split("-Q")
        return date(int(year), 3 * int(quarter) - 2, 1)
    if len(text) == 7:
        return date(int(text[:4]), int(text[5:]), 1)
    return date.fromisoformat(text)


def _rows(csv_text: str, columns: tuple[str, ...]) -> list[dict]:
    reader = csv.DictReader(io.StringIO(csv_text))
    for name in columns:
        if name not in (reader.fieldnames or []):
            raise ValueError(f"column {name!r} not found; the ECB file layout changed")
    return [r for r in reader if r["OBS_VALUE"].strip()]  # blanks skipped, never read as 0


def _fraction(cell: str) -> Decimal:
    value = Decimal(cell.strip()) / 100  # ECB publishes percent: 3.30 -> 0.033
    if not Decimal("-0.05") < value < Decimal("0.25"):  # euro rates went negative in 2014-2022
        raise ValueError(f"{cell}% is outside -5% to 25%: the unit may have changed")
    return value


def parse_ecb_csv(csv_text: str) -> list[tuple[date, Decimal]]:
    """(period, value as a fraction) from ECB csvdata."""
    return [(_period(r["TIME_PERIOD"]), _fraction(r["OBS_VALUE"]))
            for r in _rows(csv_text, ("TIME_PERIOD", "OBS_VALUE"))]


def parse_curve_csv(csv_text: str) -> list[tuple[str, date, Decimal]]:
    """(maturity like "10Y", date, spot rate as a fraction) from an ECB yield-curve file with several maturities."""
    out = []
    for r in _rows(csv_text, ("DATA_TYPE_FM", "TIME_PERIOD", "OBS_VALUE")):
        kind = r["DATA_TYPE_FM"].strip()
        if not kind.startswith("SR_"):
            raise ValueError(f"{kind!r} is not a spot rate (SR_...)")
        out.append((kind.removeprefix("SR_"), _period(r["TIME_PERIOD"]), _fraction(r["OBS_VALUE"])))
    return out


def parse_spf_csv(csv_text: str) -> list[tuple[str, date, Decimal]]:
    """(horizon, survey quarter's first day, forecast as a fraction): horizon is a year like "2027" or "LT"."""
    return [(r["FCT_HORIZON"].strip(), _period(r["TIME_PERIOD"]), _fraction(r["OBS_VALUE"]))
            for r in _rows(csv_text, ("FCT_HORIZON", "TIME_PERIOD", "OBS_VALUE"))]


def _store_rates(session: Session, series: str, source: str, rates: list[tuple[date, Decimal]]) -> int:
    if not rates:
        raise LookupError(f"the ECB file had no values for {series}")
    rows = [dict(series=series, rate_date=d, value=v, provenance="SOURCED", source=source) for d, v in rates]
    session.execute(insert(Rate).values(rows).on_conflict_do_nothing(constraint="uq_rates_series_date_source"))
    return len(rows)


def ingest_curve(session: Session, *, fetch: Callable = ecb.series_csv, today: date) -> int:
    """Store every curve maturity in one request; returns the number of observations. Re-running adds only new dates."""
    points = parse_curve_csv(fetch(ecb.AAA_CURVE_KEY, f"{today.year - HISTORY_YEARS}-01-01"))
    missing = set(ecb.CURVE_MATURITIES) - {m for m, _, _ in points}
    if missing:
        raise LookupError(f"the ECB file had no values for {', '.join(sorted(missing))}")
    return sum(_store_rates(session, curve_series(m), curve_source(m), [(d, v) for mm, d, v in points if mm == m])
               for m in ecb.CURVE_MATURITIES)


def ingest_policy_rate(session: Session, *, fetch: Callable = ecb.series_csv) -> int:
    """Store every deposit facility rate decision since 1999."""
    return _store_rates(session, DFR_SERIES, DFR_SOURCE, parse_ecb_csv(fetch(ecb.DFR_KEY, DFR_START)))


def ingest_long_rates(session: Session, *, fetch: Callable = ecb.series_csv) -> int:
    """Store the 10-year convergence yield for the Netherlands and the euro area, monthly since 2015."""
    return sum(_store_rates(session, long_rate_series(g), long_rate_source(g),
                            parse_ecb_csv(fetch(ecb.LONG_RATE_KEY.format(geo=g), LONG_RATE_START)))
               for g in LONG_RATE_GEOS)


def parse_fx_daily(csv_text: str) -> list[tuple[date, Decimal]]:
    """(day, units of a currency per euro). The rate is a price, not a percent, so it is stored as published."""
    out = []
    for r in _rows(csv_text, ("TIME_PERIOD", "OBS_VALUE")):
        value = Decimal(r["OBS_VALUE"].strip())
        if not Decimal("0.5") < value < Decimal("2.5"):  # USD 0.82-1.60, GBP 0.57-0.98 per euro since 1999
            raise ValueError(f"rate per euro {value} on {r['TIME_PERIOD']} is implausible; check the ECB file")
        out.append((date.fromisoformat(r["TIME_PERIOD"]), value))
    return out


def ingest_fx_daily(session: Session, today: date, ccy: str, *, fetch: Callable = ecb.series_csv) -> int:
    """Store the daily euro reference rate in ccy for the last FX_DAILY_YEARS years (published rates aren't revised)."""
    return _store_rates(session, fx_daily_series(ccy), fx_daily_source(ccy),
                        parse_fx_daily(fetch(ecb.fx_key(ccy), f"{today.year - FX_DAILY_YEARS}-01-01")))


def ingest_eurusd_daily(session: Session, today: date, *, fetch: Callable = ecb.series_csv) -> int:
    return ingest_fx_daily(session, today, "USD", fetch=fetch)


def ingest_spf(session: Session, *, fetch: Callable = ecb.series_csv, today: date) -> int:
    """Store the SPF HICP forecasts of the last HISTORY_YEARS survey years, every horizon; revisions overwrite."""
    forecasts = parse_spf_csv(fetch(ecb.SPF_HICP_KEY, f"{today.year - HISTORY_YEARS}-01-01"))
    if not forecasts:
        raise LookupError("the ECB file had no SPF inflation forecasts")
    rows = [dict(series=SPF_SERIES + horizon, period=survey, value=v, unit="fraction", provenance="SOURCED",
                 source=SPF_SOURCE) for horizon, survey, v in forecasts]
    stmt = insert(MacroObservation).values(rows)
    session.execute(stmt.on_conflict_do_update(constraint="uq_macro_series_period_source",
                                               set_=dict(value=stmt.excluded.value, loaded_at=stmt.excluded.loaded_at)))
    return len(rows)


def main(argv: list[str]) -> int:
    from financelab.db.session import get_sessionmaker

    if argv:
        print(__doc__)
        return 2
    today = date.today()
    with get_sessionmaker().begin() as session:
        results = {
            "euro AAA yield curve": attempt(session, "ECB euro AAA yield curve", lambda: ingest_curve(session, today=today)),
            "ECB deposit facility rate": attempt(session, "ECB deposit facility rate", lambda: ingest_policy_rate(session)),
            "10y convergence yields (NL, euro area)": attempt(session, "ECB 10y convergence yields",
                                                              lambda: ingest_long_rates(session)),
            "SPF inflation expectations": attempt(session, "ECB SPF inflation expectations",
                                                  lambda: ingest_spf(session, today=today)),
            **{f"euro reference rate in {c}": attempt(session, f"ECB EUR/{c} reference rate",
                                                      lambda c=c: ingest_fx_daily(session, today, c)) for c in FX_NAMES},
        }
    for name, status in results.items():
        print(f"{name}: {status}")
    return 0 if all(s == "ok" for s in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

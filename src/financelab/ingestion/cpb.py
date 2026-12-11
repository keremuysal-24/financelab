"""CPB September forecasts (MEV) and the outcomes they missed: load into the DB.

Usage:  python -m financelab.ingestion.cpb
For every round in providers.cpb.MEV_ROUNDS, stores the forecast for the current year (h = 0) and next year (h = 1) of
GDP volume growth, HICP inflation and the unemployment rate, as ESTIMATED. Outcomes (CBS figures as CPB publishes
them) are stored as SOURCED in two vintages: the latest round's figures, and each year's first published figure
(the first round after that year that has it), which is on the same statistical basis the forecasters had.
"""

import io
import re
import sys
import zipfile
import xml.etree.ElementTree as ET  # safe here: never fetches external entities; expat >= 2.4 caps entity expansion
from collections.abc import Callable
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from financelab.db.models import MacroObservation
from financelab.providers import cpb
from financelab.ingestion.audit import record_import

VARIABLES = {  # name -> how CPB labels the row in Bijlage 1 (wording shifts a little between rounds)
    "GDP": r"^Bruto binnenlands product \(bbp\s*[,;]\s*economische groei\)",
    "HICP": r"geharmoniseerde consumentenprijsindex \(hicp\)",
    "UNEMP": r"^Werkloze beroepsbevolking \(niveau in % beroepsbevolking\)",
}
LABELS = {"GDP": "GDP volume growth", "HICP": "HICP inflation", "UNEMP": "Unemployment rate"}
LICENCE = "CC BY 3.0 NL"

_M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_PR = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def forecast_series(var: str, horizon: int) -> str:
    return f"CPB_{var}_H{horizon}"


def outcome_series(var: str, vintage: str = "latest") -> str:
    """vintage "latest": today's figures; "first": as first published after the year ended (real-time)."""
    return f"CPB_{var}_{'OUT' if vintage == 'latest' else 'FIRST'}"


def round_source(name: str, published: date) -> str:
    return f"CPB {name} ({published:%d %b %Y}), Bijlage 1 ({LICENCE})"


def read_sheet(xlsx: bytes, name_pattern: str) -> list[list[str | None]]:
    """Cell text of the first sheet whose name matches, row by row.

    Reads the workbook XML directly (standard library): some CPB files have a style sheet openpyxl refuses, and only
    the values are needed. Numbers come back as the text Excel stored, so they become Decimal without a float.
    """
    z = zipfile.ZipFile(io.BytesIO(xlsx))
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")).iter(_PR + "Relationship")}
    sheets = {s.get("name"): "xl/" + rels[s.get(_R + "id")].lstrip("/").removeprefix("xl/")
              for s in ET.fromstring(z.read("xl/workbook.xml")).iter(_M + "sheet")}
    name = next((n for n in sheets if re.match(name_pattern, n, re.I)), None)
    if name is None:
        raise ValueError(f"no sheet matching {name_pattern!r} (sheets: {', '.join(sheets)})")
    shared = ([("".join(t.text or "" for t in si.iter(_M + "t"))) for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(_M + "si")]
              if "xl/sharedStrings.xml" in z.namelist() else [])
    rows = []
    for row in ET.fromstring(z.read(sheets[name])).iter(_M + "row"):
        cells = {}
        for c in row.iter(_M + "c"):
            col = 0
            for ch in re.match(r"[A-Z]+", c.get("r")).group():
                col = col * 26 + ord(ch) - 64
            v, kind = c.find(_M + "v"), c.get("t")
            if kind == "inlineStr":
                cells[col - 1] = "".join(t.text or "" for t in c.iter(_M + "t"))
            elif v is not None and v.text is not None:
                cells[col - 1] = shared[int(v.text)] if kind == "s" else v.text
        rows.append([cells.get(i) for i in range(max(cells) + 1)] if cells else [])
    return rows


def _percent(text: str) -> Decimal:
    # Excel stores 4.9 as 4.9000000000000004: round off the float noise, then percent -> fraction
    value = Decimal(text.strip()).quantize(Decimal("0.000001")).normalize() / 100
    if not Decimal("-0.3") < value < Decimal("0.5"):
        raise ValueError(f"{text}% is out of range: the unit may have changed")
    return value


def parse_bijlage1(rows: list[list[str | None]]) -> dict[str, dict[int, Decimal]]:
    """{variable: {year: fraction}} from CPB's 'Kerngegevens voor Nederland' table (years across, labels in column A)."""
    header = next((r for r in rows if sum(bool(c and re.fullmatch(r"(19|2\d|30)\d\d(\.0)?", c.strip())) for c in r) > 10), None)
    if header is None:
        raise ValueError("no row of years found; the CPB table layout changed")
    columns = {int(float(c)): i for i, c in enumerate(header) if c and re.fullmatch(r"(19|2\d|30)\d\d(\.0)?", c.strip())}  # 1995 twice: the revised (later) column wins
    out = {}
    for var, pattern in VARIABLES.items():
        matches = [r for r in rows if r and r[0] and re.search(pattern, r[0], re.I)]
        if len(matches) != 1:
            raise ValueError(f"{len(matches)} rows match {LABELS[var]}; the CPB table layout changed")
        row = matches[0]
        out[var] = {y: _percent(row[i]) for y, i in columns.items() if i < len(row) and row[i] not in (None, "")}
    return out


def _upsert(session: Session, values: list[dict]) -> None:
    stmt = insert(MacroObservation).values(values)
    session.execute(stmt.on_conflict_do_update(constraint="uq_macro_series_period_source",
                                               set_=dict(value=stmt.excluded.value, loaded_at=stmt.excluded.loaded_at)))


def ingest_cpb(session: Session, *, fetch: Callable[[str], bytes] = cpb.workbook,
               rounds: tuple = cpb.MEV_ROUNDS) -> tuple[int, int]:
    """Store every round's h = 0 and h = 1 forecasts and both outcome vintages; returns (forecasts, outcomes)."""
    started = datetime.now(timezone.utc)
    forecasts, first, seen = [], [], set()
    rounds = sorted(rounds, key=lambda r: r[1])
    for name, published, path in rounds:
        table = parse_bijlage1(read_sheet(fetch(path), r"bijlage_0?1($|_)"))
        src = round_source(name, published)
        for var, years in table.items():
            for h in (0, 1):
                target = published.year + h
                if target not in years:
                    raise ValueError(f"{name} has no {target} forecast for {LABELS[var]}")
                forecasts.append(dict(series=forecast_series(var, h), period=date(target, 1, 1), value=years[target],
                                      unit="fraction", provenance="ESTIMATED", source=src))
            # first published outcome: years that ended since the previous round (a gap round pushes it one round later)
            for y, v in years.items():
                if rounds[0][1].year - 1 <= y < published.year and (var, y) not in seen:
                    seen.add((var, y))
                    first.append(dict(series=outcome_series(var, "first"), period=date(y, 1, 1), value=v, unit="fraction",
                                      provenance="SOURCED", source=f"CBS, first published in {src}"))
    _upsert(session, forecasts)

    name, published, _ = rounds[-1]
    latest_table = table  # the loop ended on the newest round
    latest = [dict(series=outcome_series(var), period=date(y, 1, 1), value=v, unit="fraction", provenance="SOURCED",
                   source=f"CBS, as published in {round_source(name, published)}")
              for var, years in latest_table.items() for y, v in years.items() if y < published.year]
    # one set of outcomes at a time: a new round replaces the latest vintage (and can add first releases)
    session.execute(delete(MacroObservation).where(MacroObservation.series.in_(
        [outcome_series(v, k) for v in VARIABLES for k in ("latest", "first")])))
    _upsert(session, latest + first)
    record_import(session, "CPB MEV forecasts and outcomes", started, rows=len(forecasts) + len(latest) + len(first))
    return len(forecasts), len(latest) + len(first)


def main(argv: list[str]) -> int:
    from financelab.db.session import get_sessionmaker

    if argv:
        print(__doc__)
        return 2
    with get_sessionmaker().begin() as session:
        n_forecasts, n_outcomes = ingest_cpb(session)
    print(f"Stored {n_forecasts} CPB forecasts from {len(cpb.MEV_ROUNDS)} September rounds and {n_outcomes} outcomes")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

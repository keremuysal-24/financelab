"""Turn typed sector rows into Decimals, then call core.attribution. Every weight and return is the user's input."""

from decimal import Decimal

from financelab.core.attribution import Attribution, SectorInput, brinson
from financelab.core.values import Tagged
from financelab.services.parsing import number

MAX_SECTORS = 30


def compute_attribution(rows: str) -> Tagged[Attribution]:
    """rows: one line per sector, "sector, portfolio weight %, portfolio return %, benchmark weight %, benchmark return %"."""
    return brinson(parse_attribution(rows))


def parse_attribution(rows: str) -> list[SectorInput]:
    """The typed sector lines as fractions. Raises ValueError on a malformed line."""
    parsed = []
    for n, line in enumerate((x for x in rows.splitlines() if x.strip()), start=1):
        parts = [p.strip() for p in line.split(",")]
        if len(parts) != 5 or not parts[0]:
            raise ValueError(f"Line {n}: write it as 'sector, portfolio weight %, portfolio return %, benchmark weight %, benchmark return %'")
        name = parts[0]
        labels = ("portfolio weight", "portfolio return", "benchmark weight", "benchmark return")
        parsed.append(SectorInput(name, *(number(f"{name} {label}", v) / Decimal(100) for label, v in zip(labels, parts[1:]))))
    if len(parsed) > MAX_SECTORS:
        raise ValueError(f"At most {MAX_SECTORS} sectors")
    return parsed

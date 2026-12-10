"""Turn typed holdings into Decimal, then call core.rebalance. Every value and target is the user's input."""

from decimal import Decimal

from financelab.core.rebalance import Holding, Rebalance, rebalance
from financelab.core.values import Money, Tagged
from financelab.services.parsing import number


def compute_rebalance(holdings: str, band_pct: str, currency: str = "EUR") -> Tagged[Rebalance]:
    """holdings: one line per holding, "name, value, target %". band in percentage points. Raises ValueError."""
    parsed = []
    for n, line in enumerate((x for x in holdings.splitlines() if x.strip()), start=1):
        parts = [p.strip() for p in line.split(",")]
        if len(parts) != 3 or not parts[0]:
            raise ValueError(f"Line {n}: write it as 'name, value, target %' (no thousands separators)")
        name, value, target = parts
        parsed.append(Holding(name, Money(number(f"{name} value", value), currency), number(f"{name} target", target) / Decimal(100)))
    if len(parsed) > 50:
        raise ValueError("At most 50 holdings")
    return rebalance(parsed, number("Band", band_pct) / Decimal(100))

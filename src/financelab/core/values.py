"""Building blocks every calculation uses: money, provenance and missing values.

Pure code only: no I/O, DB, network or UI.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum


def parse_decimal(text: str) -> Decimal | None:
    """Parse user-typed text like "100.50" exactly. None if it isn't a finite number."""
    try:
        value = Decimal(text.strip())
    except InvalidOperation:
        return None
    return value if value.is_finite() else None  # Decimal accepts "NaN" and "Infinity"


class Provenance(StrEnum):
    SOURCED = "SOURCED"  # taken directly from an external source
    CALCULATED = "CALCULATED"  # derived by a formula from other values
    ESTIMATED = "ESTIMATED"  # forecast or judgment-based
    ASSUMPTION = "ASSUMPTION"  # user- or model-supplied input


class CurrencyMismatchError(ValueError):
    pass


@dataclass(frozen=True)
class Money:
    amount: Decimal
    currency: str  # ISO 4217 code, e.g. "USD"

    def __post_init__(self):
        # float can't represent most decimals exactly (Decimal(0.1) != Decimal("0.1"))
        if not isinstance(self.amount, Decimal):
            raise TypeError(f"amount must be Decimal, got {type(self.amount).__name__}")
        if len(self.currency) != 3 or not self.currency.isalpha() or not self.currency.isupper():
            raise ValueError(f"currency must be a 3-letter uppercase ISO code, got {self.currency!r}")

    def _check(self, other: "Money") -> None:
        if other.currency != self.currency:
            raise CurrencyMismatchError(f"{self.currency} vs {other.currency}: convert explicitly first")

    def __add__(self, other: "Money") -> "Money":
        self._check(other)
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: "Money") -> "Money":
        self._check(other)
        return Money(self.amount - other.amount, self.currency)


@dataclass(frozen=True)
class Tagged[T]:
    """A value plus where it came from. value=None means missing, and needs a reason."""

    value: T | None
    provenance: Provenance
    source: str | None = None  # required when SOURCED
    missing_reason: str | None = None  # required when value is None

    def __post_init__(self):
        if self.value is None and not self.missing_reason:
            raise ValueError("missing value needs a missing_reason")
        if self.value is not None and self.missing_reason:
            raise ValueError("missing_reason given but value is present")
        if self.provenance is Provenance.SOURCED and not self.source:
            raise ValueError("SOURCED value needs a source reference")

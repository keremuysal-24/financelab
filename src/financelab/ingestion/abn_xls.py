"""Read an ABN AMRO transaction export (.xls, one row per booked transaction) into transactions.

The layout has no counterparty column: the name sits inside the description, in one of three formats:
- card payments ("BEA, ..." in a shop, "eCom, ..." online): the merchant after the wallet ("Apple Pay",
  "Betaalpas"), up to ",PAS", "NR:" or the payment's date
- SEPA transfers and direct debits: the "Naam:" field
- iDEAL / Wero and other "/TRTP/" lines: the "/NAME/" field
Interest ("RENTE") and bank costs have none, so they get an empty counterparty.

Every row carries the balance before and after it. A row where start balance + amount != end balance is
refused: the file was cut, edited or misread, and its totals can't be trusted.

Usage:  python -m financelab.ingestion.abn_xls export.xls     (keep bank files in the git-ignored private/ folder)
"""

import re
import sys
from datetime import date
from decimal import Decimal

import xlrd

from financelab.core.spending import Transaction
from financelab.core.values import Money

MAX_ROWS = 100_000  # years of a busy account; refuses a small file that declares a huge sheet
MAX_DESCRIPTION = 512  # real descriptions are under 300 characters; bounds the regex work per row

HEADER = ["accountNumber", "mutationcode", "transactiondate", "valuedate", "startsaldo", "endsaldo", "amount", "description"]

_CARD = re.compile(r"^(?:BEA|eCom),\s*(?:(?:Apple Pay|Google Pay|Betaalpas)\s+)?(.*?)\s*(?:,PAS|\s+NR:|\s\d\d\.\d\d\.\d\d/|$)")
_SEPA_NAME = re.compile(r"Naam:\s*(.+?)(?:\s{2,}|\s+[A-Z][\w.]*:|$)")  # up to the padding or the next "Field:"
_TRTP_NAME = re.compile(r"/NAME/(.*?)(?:/[A-Z]{3,5}/|$)")  # up to the next "/KEY/"


def counterparty(description: str) -> str:
    """The other party's name, or "" when the description names none (interest, bank costs)."""
    description = description[:MAX_DESCRIPTION]
    if card := _CARD.match(description):
        return " ".join(card.group(1).split())  # the export pads fields with spaces; one space between words
    if m := _TRTP_NAME.search(description) or _SEPA_NAME.search(description):
        return " ".join(m.group(1).split())
    return ""


def _decimal(x: float | str) -> Decimal:
    return Decimal(repr(x)) if isinstance(x, float) else Decimal(str(x))  # repr: the shortest exact form, 12.3 not 12.29999…


def _iban(account: int) -> str:
    """The ABN AMRO IBAN of an account number: NL + 2 check digits + ABNA + 10 digits (ISO 13616, mod 97)."""
    bban = f"ABNA{account:010d}"
    number = int("".join(str(int(c, 36)) for c in bban + "NL00"))  # letters as 10..35, the country code moved to the end
    return f"NL{98 - number % 97:02d}{bban}"


def parse_rows(rows: list[list]) -> tuple[list[Transaction], list[str]]:
    """Header row + data rows -> (transactions, the file's own accounts as IBANs, e.g. "nl02abna0123456789")."""
    if not rows or [str(h).strip() for h in rows[0]] != HEADER:
        raise ValueError(f"not an ABN AMRO export: expected the columns {', '.join(HEADER)}")
    out, own = [], set()
    for n, row in enumerate(rows[1:], start=2):  # n = the row number as Excel shows it
        if all(v in ("", None) for v in row):
            continue
        account, ccy, booked, _, start, end, amount, description = row
        try:
            start_, amount_, end_ = _decimal(start), _decimal(amount), _decimal(end)
            booked_ = int(booked)
        except (ArithmeticError, ValueError, TypeError):
            raise ValueError(f"row {n}: a balance, amount or date is not a number") from None
        if start_ + amount_ != end_:
            raise ValueError(f"row {n}: start balance {start_} + amount {amount_} is not the end balance {end_}")
        if not re.fullmatch(r"[A-Z]{3}", str(ccy)):
            raise ValueError(f"row {n}: no currency code (got {ccy!r})")
        day = str(booked_)  # yyyymmdd stored as a number
        description = str(description)[:MAX_DESCRIPTION]
        out.append(Transaction(date(int(day[:4]), int(day[4:6]), int(day[6:])), Money(amount_, ccy),
                               counterparty(description), " ".join(description.split())))
        own.add(_iban(int(account)).casefold())
    return out, sorted(own)


def parse_abn_xls(data: bytes) -> tuple[list[Transaction], list[str]]:
    sheet = xlrd.open_workbook(file_contents=data, on_demand=True).sheet_by_index(0)
    if sheet.nrows > MAX_ROWS or sheet.ncols > len(HEADER):
        raise ValueError(f"the sheet is {sheet.nrows:,} rows x {sheet.ncols} columns; expected at most "
                         f"{MAX_ROWS:,} x {len(HEADER)}")
    return parse_rows([sheet.row_values(r) for r in range(sheet.nrows)])


if __name__ == "__main__":
    from financelab.core.spending import OWN_TRANSFERS, Rule, monthly_summary

    with open(sys.argv[1], "rb") as f:
        transactions, own_accounts = parse_abn_xls(f.read())
    print(f"{len(transactions)} transactions, {len(own_accounts)} own accounts; every row's balance reconciles")
    for m in monthly_summary(transactions, [Rule(OWN_TRANSFERS, a) for a in own_accounts]):
        print(f"{m.month:%Y-%m}  in {m.income.amount:>10}  out {m.spending.amount:>10}  own transfers {m.own_transfers.amount}")

"""Read a CAMT.053 bank statement (ISO 20022 XML) into transactions.

Dutch banks (ING, Rabobank, ABN AMRO, ASN/SNS, bunq) all offer CAMT.053 as a download. It is
the European standard statement format, so one parser covers them, unlike their CSV layouts.

Usage:  python -m financelab.ingestion.camt statement.xml [rules.csv]
rules.csv has lines "category,pattern" (e.g. "Groceries,albert heijn"); the first match wins.
Prints a monthly summary with spending per category, then the recurring payments. Nothing is stored: bank exports are personal
data, so keep them out of the repository (never commit them).

Only booked entries are read (Sts = BOOK; pending ones can still change). The schema version
(camt.053.001.02, .08, ...) differs per bank, so tags are matched by local name, ignoring the namespace.
"""

import csv
import sys
import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal

from financelab.core.spending import Rule, Transaction, monthly_summary, recurring
from financelab.core.values import Money


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _find(el: ET.Element, *path: str) -> ET.Element | None:
    """Follow child tags by local name, e.g. _find(entry, "BookgDt", "Dt")."""
    for name in path:
        el = next((c for c in el if _local(c.tag) == name), None)
        if el is None:
            return None
    return el


def _text(el: ET.Element, *path: str) -> str:
    found = _find(el, *path)
    return (found.text or "").strip() if found is not None else ""


def _status(entry: ET.Element) -> str:
    # camt.053.001.02 has <Sts>BOOK</Sts>; later versions wrap it as <Sts><Cd>BOOK</Cd></Sts>.
    return _text(entry, "Sts", "Cd") or _text(entry, "Sts")


def parse_camt053(xml: bytes) -> list[Transaction]:
    """Booked entries of every statement in the file. Debits come out negative."""
    # Your own bank file, read locally: ElementTree never fetches external entities, and the bundled
    # expat (2.4+) refuses billion-laughs entity expansion, so defusedxml would add a dependency for little.
    # A CAMT.053 file never needs a DTD; refusing one rules out entity tricks whatever the parser does.
    if b"<!DOCTYPE" in xml.upper():
        raise ET.ParseError("a DOCTYPE is not allowed in a CAMT.053 statement")
    root = ET.fromstring(xml)
    out = []
    for entry in root.iter():
        if _local(entry.tag) != "Ntry" or _status(entry) != "BOOK":
            continue
        amt = _find(entry, "Amt")
        if amt is None or not amt.get("Ccy"):
            raise ValueError("entry without an amount or currency")
        value = Decimal(amt.text.strip())
        indicator = _text(entry, "CdtDbtInd")
        if indicator not in ("DBIT", "CRDT"):
            raise ValueError(f"entry without a debit/credit indicator (got {indicator!r})")
        sign = -1 if indicator == "DBIT" else 1
        booked = date.fromisoformat((_text(entry, "BookgDt", "Dt") or _text(entry, "BookgDt", "DtTm"))[:10])
        tx = _find(entry, "NtryDtls", "TxDtls")
        # Money out: the other party is the creditor. Money in: the debtor.
        party = "Cdtr" if sign < 0 else "Dbtr"
        counterparty = (
            (_text(tx, "RltdPties", party, "Nm") or _text(tx, "RltdPties", party, "Pty", "Nm")) if tx is not None else ""
        )
        description = (_text(tx, "RmtInf", "Ustrd") if tx is not None else "") or _text(entry, "AddtlNtryInf")
        out.append(Transaction(booked, Money(sign * value, amt.get("Ccy")), counterparty, description))
    return out


def read_rules(path: str) -> list[Rule]:
    with open(path, newline="", encoding="utf-8") as f:
        return [Rule(row[0].strip(), row[1].strip()) for row in csv.reader(f) if len(row) >= 2 and row[1].strip()]


def main(path: str, rules_path: str | None = None) -> None:
    with open(path, "rb") as f:
        transactions = parse_camt053(f.read())
    rules = read_rules(rules_path) if rules_path else []
    print(f"{len(transactions)} booked transactions")
    for m in monthly_summary(transactions, rules):
        rate = f"{m.savings_rate.value:.1%}" if m.savings_rate.value is not None else m.savings_rate.missing_reason
        print(f"{m.month:%Y-%m}  in {m.income.amount:>10}  out {m.spending.amount:>10}  savings rate {rate}  own transfers {m.own_transfers.amount}")
        for category, spent in m.by_category.items():
            print(f"    {category:<20} {spent.amount:>10}")
    for r in recurring(transactions):
        print(f"recurring: {r.counterparty}  {r.amount.amount} {r.amount.currency}  in {r.months} months")


if __name__ == "__main__":
    main(*sys.argv[1:3])

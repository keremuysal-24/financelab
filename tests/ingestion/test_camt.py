"""A made-up CAMT.053 statement (illustrative names and amounts, not a real account)."""

from datetime import date
from decimal import Decimal

import pytest

from financelab.ingestion.camt import parse_camt053

STATEMENT = b"""<?xml version="1.0" encoding="UTF-8"?>
<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.02">
 <BkToCstmrStmt><Stmt>
  <Ntry>
   <Amt Ccy="EUR">800.00</Amt><CdtDbtInd>DBIT</CdtDbtInd><Sts>BOOK</Sts>
   <BookgDt><Dt>2026-01-01</Dt></BookgDt>
   <NtryDtls><TxDtls>
    <RltdPties><Cdtr><Nm>Verhuurder</Nm></Cdtr></RltdPties>
    <RmtInf><Ustrd>Huur januari</Ustrd></RmtInf>
   </TxDtls></NtryDtls>
  </Ntry>
  <Ntry>
   <Amt Ccy="EUR">2000.00</Amt><CdtDbtInd>CRDT</CdtDbtInd><Sts><Cd>BOOK</Cd></Sts>
   <BookgDt><DtTm>2026-01-25T09:00:00</DtTm></BookgDt>
   <NtryDtls><TxDtls>
    <RltdPties><Dbtr><Pty><Nm>Werkgever BV</Nm></Pty></Dbtr></RltdPties>
   </TxDtls></NtryDtls>
   <AddtlNtryInf>Salaris</AddtlNtryInf>
  </Ntry>
  <Ntry>
   <Amt Ccy="EUR">5.00</Amt><CdtDbtInd>DBIT</CdtDbtInd><Sts>PDNG</Sts>
   <BookgDt><Dt>2026-01-30</Dt></BookgDt>
  </Ntry>
 </Stmt></BkToCstmrStmt>
</Document>"""


def test_parses_booked_entries_with_sign_party_and_description():
    rent, salary = parse_camt053(STATEMENT)  # the pending entry is skipped
    assert rent.amount.amount == Decimal("-800.00") and rent.amount.currency == "EUR"
    assert rent.booked == date(2026, 1, 1)
    assert (rent.counterparty, rent.description) == ("Verhuurder", "Huur januari")
    # newer schema shapes: <Sts><Cd>, <DtTm>, <Pty><Nm>, and AddtlNtryInf as the fallback description
    assert salary.amount.amount == Decimal("2000.00") and salary.booked == date(2026, 1, 25)
    assert (salary.counterparty, salary.description) == ("Werkgever BV", "Salaris")


def test_entry_without_debit_credit_indicator_is_refused():
    broken = STATEMENT.replace(b"<CdtDbtInd>DBIT</CdtDbtInd>", b"", 1)
    with pytest.raises(ValueError, match="debit/credit"):
        parse_camt053(broken)


def test_rejects_a_doctype():
    import pytest
    from xml.etree.ElementTree import ParseError
    from financelab.ingestion.camt import parse_camt053
    bomb = b'<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "aaaa">]><Document>&a;</Document>'
    with pytest.raises(ParseError, match="DOCTYPE"):
        parse_camt053(bomb)

"""ABN AMRO XLS export. abn_sample.xls holds made-up rows (illustrative names, IBANs and amounts) for two own accounts:

Account 123456789, January 2026: card -50 at Supermarkt Noord, +10 back from it (a refund); iDEAL -10 to Streamdienst BV;
salary +1,999; -500 to my other account 987654321; interest +1. Account 987654321: +500 from the first account.

Hand example: income 1,999 + 1 = 2,000; spending 50 - 10 + 10 = 50; own transfers -500 out and +500 in = 0 net;
net 1,950; savings rate 1,950 / 2,000 = 97.5%.
"""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from financelab.core.spending import OWN_TRANSFERS, Rule, categorise, monthly_summary
from financelab.ingestion.abn_xls import HEADER, counterparty, parse_abn_xls, parse_rows

SAMPLE = (Path(__file__).parent / "abn_sample.xls").read_bytes()


def test_reads_rows_with_sign_date_currency_and_counterparty():
    txs, own = parse_abn_xls(SAMPLE)
    assert [t.counterparty for t in txs] == [
        "Supermarkt Noord", "Supermarkt Noord", "Streamdienst BV", "Werkgever BV", "J Jansen", "J Jansen", ""]
    assert txs[0].booked == date(2026, 1, 5) and txs[0].amount.amount == Decimal("-50") and txs[0].amount.currency == "EUR"
    assert own == ["nl02abna0123456789", "nl51abna0987654321"]  # the file's own accounts as IBANs (check digits computed)


def test_hand_example_two_accounts_transfers_cancel_and_refund_nets():
    txs, own = parse_abn_xls(SAMPLE)
    rules = [Rule(OWN_TRANSFERS, p) for p in own]
    assert [categorise(t, rules) for t in txs if t.counterparty == "J Jansen"] == [OWN_TRANSFERS, OWN_TRANSFERS]  # both legs
    (jan,) = monthly_summary(txs, rules)
    assert (jan.income.amount, jan.spending.amount, jan.own_transfers.amount, jan.net.amount) == (2000, 50, 0, 1950)
    assert jan.savings_rate.value == Decimal("0.975")


def test_a_row_whose_balance_does_not_add_up_is_refused():
    # 100 + (-30) should end at 70, not 80
    rows = [HEADER, [123456789, "EUR", 20260101, 20260101, 100.0, 80.0, -30.0, "RENTE"]]
    with pytest.raises(ValueError, match="row 2: start balance 100.0 \\+ amount -30.0 is not the end balance 80.0"):
        parse_rows(rows)


def test_another_layout_is_refused_with_the_expected_columns():
    with pytest.raises(ValueError, match="expected the columns"):
        parse_rows([["Datum", "Bedrag"], ["2026-01-01", "5"]])


@pytest.mark.parametrize("description, name", [
    ("BEA, Apple Pay                  Supermarkt Noord,PAS123          NR:AB12CD, 05.01.26/18:02     AMSTERDAM",
     "Supermarkt Noord"),
    ("BEA, Betaalpas                  Bakkerij,PAS123          NR:AB12CD", "Bakkerij"),
    ("eCom, Betaalpas                  Web  Winkel BV                  NR:AB12CD 08.01.26/09.15       AMSTERDAM",
     "Web Winkel BV"),  # online: no ",PAS"; a double space inside the name becomes one
    ("eCom, Apple Pay Reisbureau 08.01.26/09:15 AMSTERDAM, Land: NLD", "Reisbureau"),
    ("SEPA Incasso algemeen doorlopend Incassant: NL00ZZZ000000000000  Naam: Zorgverzekeraar NV       Machtiging: 1",
     "Zorgverzekeraar NV"),
    ("/TRTP/SEPA OVERBOEKING/IBAN/NL20INGB0001234567/BIC/INGBNL2A/NAME/Streamdienst BV/REMI/Abonnement/EREF/1",
     "Streamdienst BV"),
    ("RENTE                            PERIODE 01.01.2026 - 31.01.2026", ""),
])
def test_counterparty_from_each_description_format(description, name):
    assert counterparty(description) == name


def test_a_row_with_text_where_a_number_belongs_is_refused():
    with pytest.raises(ValueError, match="row 2: a balance, amount or date is not a number"):
        parse_rows([HEADER, [123456789, "EUR", 20260101, 20260101, "lots", 80.0, -30.0, "RENTE"]])

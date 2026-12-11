"""Illustrative companies, not real data.

Hand example: three peers, each price 10 x 10m shares = market cap 100m and EBITDA 10m, with claims -20m, 0 and +20m,
so EV = 80, 100, 120 and EV/EBITDA = 8x, 10x, 12x: Q1 9x, median 10x, Q3 11x. The target has EBITDA 50m, claims 100m
and 10m shares: at the median, (10 x 50 - 100) / 10 = 40 per share.
"""

from datetime import date
from decimal import Decimal as D
from io import BytesIO

from openpyxl import load_workbook

from financelab.core.comps import ImpliedRange
from financelab.core.values import Money, Provenance, Tagged
from financelab.reports.comps_workbook import comps_workbook
from financelab.services.comps import CompsResult, CompsRow

M = D(1_000_000)
S = lambda v: Tagged(v, Provenance.SOURCED, "illustrative")  # noqa: E731


def row(ticker, claims_m, ebitda_m, shares_m=D(10), net_income=S(Money(D(5) * M, "EUR"))):
    money = lambda x: S(Money(x * M, "EUR"))  # noqa: E731
    return CompsRow(ticker, f"{ticker} NV", date(2025, 12, 31), S(Money(D(10), "EUR")), S(shares_m * M), money(claims_m),
                    money(claims_m), "IFRS 16", {"ebitda": money(ebitda_m), "ebit": money(ebitda_m / 2), "net_income": net_income}, {}, "EUR")


def workbook():
    missing = Tagged(None, Provenance.SOURCED, "illustrative", missing_reason="not in the filing")
    peers = [row("AAA", D(-20), D(10)), row("BBB", D(0), D(10)), row("CCC", D(20), D(10), net_income=missing)]
    implied = {"ev_ebitda": S(ImpliedRange(*(Money(D(x), "EUR") for x in (35, 40, 45)))),
               "ev_ebit": S(ImpliedRange(*(Money(D(x), "EUR") for x in (1, 2, 3)))),
               "pe": Tagged(None, Provenance.CALCULATED, missing_reason="need at least 3 peers")}
    result = CompsResult(date(2026, 12, 11), row("TGT", D(100), D(50)), peers, {}, implied)
    buf = BytesIO()
    comps_workbook(result).save(buf)
    return load_workbook(BytesIO(buf.getvalue()))


def test_inputs_are_typed_values_and_multiples_are_formulas():
    ws = workbook()["Comps"]
    assert [ws[f"{c}5"].value for c in "AEFGH"] == ["AAA", 10, 10, -20, 10]  # amounts in millions
    assert ws["E5"].font.color.rgb.endswith("0000FF")  # blue: typed in
    assert ws["K5"].value == '=IF(AND(ISNUMBER(E5),ISNUMBER(F5)),E5*F5,"n/a")'
    assert ws["M5"].value == '=IF(AND(ISNUMBER(L5),ISNUMBER(H5),H5>0),L5/H5,"n/a")'
    assert ws["J7"].value is None  # missing stays blank, never 0


def test_peer_statistics_use_median_and_quartile_over_the_peers_only():
    ws = workbook()["Comps"]
    labels = {ws[f"A{r}"].value: r for r in range(1, ws.max_row + 1)}
    assert ws[f"M{labels['Peer median']}"].value == '=IF(COUNT(M5:M7)>=3,MEDIAN(M5:M7),"n/a")'
    assert ws[f"M{labels['Peer Q1']}"].value == '=IF(COUNT(M5:M7)>=3,QUARTILE(M5:M7,1),"n/a")'
    assert ws[f"O{labels['Peers counted']}"].value == "=COUNT(O5:O7)"


def test_implied_value_per_share_and_check_cell():
    ws = workbook()["Comps"]
    labels = {ws[f"A{r}"].value: r for r in range(1, ws.max_row + 1)}
    t, r, med = labels["TGT"], labels["EV/EBITDA"], labels["Peer median"]
    assert ws[f"C{r}"].value == (f"=IF(AND(ISNUMBER(M{med}),ISNUMBER(H{t}),ISNUMBER(F{t}),ISNUMBER(G{t}),H{t}>0),"
                                 f'(M{med}*H{t}-G{t})/F{t},"n/a")')
    assert ws[f"E{r}"].value == 40 and ws[f"F{r}"].value.startswith(f"=IF(AND(ISNUMBER(C{r}),ISNUMBER(E{r}))")
    assert ws[f"E{labels['P/E']}"].value is None  # FinanceLab had no P/E answer: nothing pasted


def test_sources_sheet_lists_provenance_and_missing_reasons():
    s = workbook()["Sources"]
    rows = [tuple(c.value for c in r) for r in s.iter_rows(min_row=2)]
    assert ("CCC", "Net income (m)", "SOURCED", "missing: not in the filing") in rows
    assert len(rows) == 4 * 6  # four companies x six inputs

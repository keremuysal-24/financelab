"""Trading comps as an Excel workbook with live formulas: change a peer's price or EBITDA and every statistic moves.

Two sheets, as in a deal team's comps file: Comps (blue: each company's figures as FinanceLab loaded them; black:
market cap, EV, multiples, peer statistics and the target's implied value per share, all formulas) and Sources
(where each input came from, or why it is missing). The formulas mirror core.comps; a Check cell per multiple ties
the sheet to FinanceLab's own median answer.
"""

from decimal import Decimal

from openpyxl import Workbook

from financelab.core.comps import MIN_PEERS
from financelab.core.values import Money, Tagged
from financelab.reports.dcf_workbook import BOLD, INPUT, NUM
from financelab.services.comps import CompsResult, CompsRow

MULT = '0.00"x"'
MILLION = Decimal(1_000_000)
# column letter -> (header, where the value comes from)
INPUTS = {
    "E": ("Price", lambda r: r.price),
    "F": ("Diluted shares (m)", lambda r: r.shares),
    "G": ("Net debt + minorities - associates (m)", lambda r: r.claims),
    "H": ("EBITDA (m)", lambda r: r.values["ebitda"]),
    "I": ("EBIT (m)", lambda r: r.values["ebit"]),
    "J": ("Net income (m)", lambda r: r.values["net_income"]),
}
# multiple key -> (column, header, numerator column, denominator column)
MULTIPLE_COLS = {"ev_ebitda": ("M", "EV/EBITDA", "L", "H"), "ev_ebit": ("N", "EV/EBIT", "L", "I"), "pe": ("O", "P/E", "K", "J")}
STATS = [("Peer low", "MIN({r})"), ("Peer Q1", "QUARTILE({r},1)"), ("Peer median", "MEDIAN({r})"),
         ("Peer Q3", "QUARTILE({r},3)"), ("Peer high", "MAX({r})")]  # QUARTILE = QUARTILE.INC, as core.comps


def _cell(t: Tagged, col: str):
    """The number to type in: amounts in millions, the price per share as is; blank when missing (never 0)."""
    v = t.value
    if v is None:
        return None
    v = v.amount if isinstance(v, Money) else v
    return v if col == "E" else v / MILLION


def _company(ws, r: int, row: CompsRow) -> None:
    ws.append([row.ticker, row.name, row.period_end, row.currency] + [_cell(get(row), c) for c, (_, get) in INPUTS.items()])
    for c in INPUTS:
        ws[f"{c}{r}"].font, ws[f"{c}{r}"].number_format = INPUT, NUM
    ok = lambda *cells: ",".join(f"ISNUMBER({x}{r})" for x in cells)  # noqa: E731
    ws[f"K{r}"] = f'=IF(AND({ok("E", "F")}),E{r}*F{r},"n/a")'
    ws[f"L{r}"] = f'=IF(AND({ok("K", "G")}),K{r}+G{r},"n/a")'
    for col, _, num, den in MULTIPLE_COLS.values():
        # a zero or negative denominator gives no meaningful multiple: left out, as in core.comps
        ws[f"{col}{r}"] = f'=IF(AND({ok(num, den)},{den}{r}>0),{num}{r}/{den}{r},"n/a")'
        ws[f"{col}{r}"].number_format = MULT
    for c in "KL":
        ws[f"{c}{r}"].number_format = NUM


def comps_workbook(c: CompsResult) -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = "Comps"
    ws.append([f"Trading comparables for {c.target.ticker} ({c.target.name}), prices as of {c.as_of}"])
    ws["A1"].font = BOLD
    ws.append(["Blue = figures as loaded (see Sources), black = formulas. Amounts in millions of each company's "
               "reporting currency; last fiscal year, not LTM. Illustrative model output, not advice."])
    ws.append([])
    ws.append(["Ticker", "Name", "FY end", "Currency"] + [h for h, _ in INPUTS.values()] + ["Market cap (m)", "EV (m)"]
              + [h for _, h, _, _ in MULTIPLE_COLS.values()])  # row 4
    for cell in ws[4]:
        cell.font = BOLD
    first, last = 5, 4 + len(c.peers)
    for k, p in enumerate(c.peers):
        _company(ws, first + k, p)

    ws.append([])
    stat_row = {}
    for label, f in STATS + [("Peers counted", "COUNT({r})")]:
        ws.append([label])
        r = ws.max_row
        stat_row[label] = r
        for col, *_ in MULTIPLE_COLS.values():
            rng = f"{col}{first}:{col}{last}"
            ws[f"{col}{r}"] = (f"={f.format(r=rng)}" if label == "Peers counted" else
                               f'=IF(COUNT({rng})>={MIN_PEERS},{f.format(r=rng)},"n/a")')
            ws[f"{col}{r}"].number_format = "0" if label == "Peers counted" else MULT
        if label == "Peer median":
            ws[f"A{r}"].font = BOLD
    ws.append([f"Statistics are over the peers only (the target is left out) and need at least {MIN_PEERS} usable multiples."])

    ws.append([])
    ws.append(["Target"])
    ws[f"A{ws.max_row}"].font = BOLD
    t = ws.max_row + 1
    _company(ws, t, c.target)

    ws.append([])
    ws.append([f"Implied value per share ({c.target.currency})", "At peer Q1", "At peer median", "At peer Q3",
               "FinanceLab median", "Check"])
    for cell in ws[ws.max_row]:
        cell.font = BOLD
    for key, (col, label, num, den) in MULTIPLE_COLS.items():
        ws.append([label])
        r = ws.max_row
        for out, stat in zip("BCD", ("Peer Q1", "Peer median", "Peer Q3")):
            m = f"{col}{stat_row[stat]}"
            value = f"({m}*{den}{t}-G{t})/F{t}" if num == "L" else f"{m}*{den}{t}/F{t}"  # EV multiples: claims come off
            needs = [m, f"{den}{t}", f"F{t}"] + ([f"G{t}"] if num == "L" else [])
            ws[f"{out}{r}"] = (f'=IF(AND({",".join(f"ISNUMBER({x})" for x in needs)},{den}{t}>0),{value},"n/a")')
            ws[f"{out}{r}"].number_format = NUM
        implied = c.implied_per_share[key].value
        ws[f"E{r}"] = None if implied is None else implied.mid.amount
        ws[f"E{r}"].font, ws[f"E{r}"].number_format = INPUT, NUM  # pasted from the app: doesn't move with the inputs
        # A cent: FinanceLab rounds nothing. A gap is expected once you change an input.
        ws[f"F{r}"] = (f'=IF(AND(ISNUMBER(C{r}),ISNUMBER(E{r})),IF(ABS(C{r}-E{r})<0.01,"OK: matches FinanceLab",'
                       f'"Differs: inputs changed since download"),IF(AND(C{r}="n/a",E{r}=""),"OK: both n/a","Differs"))')
    ws.append(["EV multiples: (multiple x target metric - net debt - minorities + associates) / diluted shares. "
               "P/E: multiple x net income / diluted shares."])
    for col, width in zip("ABCDEFGHIJKLMNO", (12, 28, 12, 10, 12, 14, 16, 14, 14, 14, 16, 16, 12, 12, 12)):
        ws.column_dimensions[col].width = width

    s = wb.create_sheet("Sources")
    s.append(["Ticker", "Input", "Provenance", "Source, or why it is missing"])
    for cell in s[1]:
        cell.font = BOLD
    for row in c.peers + [c.target]:
        for header, get in INPUTS.values():
            v = get(row)
            s.append([row.ticker, header, str(v.provenance), v.source if v.value is not None else f"missing: {v.missing_reason}"])
    for col, width in zip("ABCD", (10, 38, 14, 90)):
        s.column_dimensions[col].width = width
    return wb

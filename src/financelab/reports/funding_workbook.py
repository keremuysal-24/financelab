"""Pension funding ratio as an Excel workbook with live formulas: change the rate or the assets and every figure moves.

Two sheets: Inputs (blue: typed in, every one an ASSUMPTION; on the curve, each year's rate is SOURCED from the ECB)
and Liabilities (black: one row per payment year with its discount factor, PV and duration term; then the funding
ratio, hedge ratio and the rate-shock table, where the liabilities are re-priced exactly with SUMPRODUCT and the
assets move by their duration). The formulas mirror core.pension; a Check cell ties the sheet to FinanceLab.
"""

from openpyxl import Workbook

from financelab.core.pension import RATE_SHOCKS
from financelab.reports.dcf_workbook import BOLD, INPUT, NUM, PCT, _name
from financelab.services.pension import FundingExport

YEARS_FMT = '0.00" years"'


def funding_workbook(x: FundingExport) -> Workbook:
    ccy, n = x.assets.currency, len(x.zeros)
    wb = Workbook()
    ws = wb.active
    ws.title = "Inputs"
    ws.append([f"Pension funding ratio inputs (amounts in {ccy})", None, None,
               "Every input is your assumption; an illustrative fund, not advice."])
    ws["A1"].font = BOLD
    ws.append(["Input", "Value", "Unit", "Provenance"])
    for c in ws[2]:
        c.font = BOLD
    rows = [
        ("Assets", "Assets", x.assets.amount, ccy, NUM, "ASSUMPTION"),
        ("Asset modified duration", "AssetDuration", x.asset_duration, "years", YEARS_FMT, "ASSUMPTION"),
        ("Pension paid a year", "AnnualPayment", x.payment.amount, ccy, NUM, "ASSUMPTION"),
    ]
    if x.flat_rate is not None:
        rows.append(("Discount rate (flat)", "DiscountRate", x.flat_rate, "% a year", PCT, "ASSUMPTION"))
    for label, name, value, unit, fmt, prov in rows:
        ws.append([label, value, unit, prov])
        ws.cell(ws.max_row, 2).font, ws.cell(ws.max_row, 2).number_format = INPUT, fmt
        _name(wb, name, f"Inputs!$B${ws.max_row}")
    if x.flat_rate is None:
        ws.append(["Discount rates", "per year", None, f"SOURCED: {x.source}, curve of {x.curve_date}"])
    last = 4 + n
    ws.append(["Years of payments", f"=COUNT(Liabilities!A5:A{last})", "years", "CALCULATED"])
    ws.append(["One row per payment year on the Liabilities sheet: change the years in FinanceLab and download again."])
    for col, width in zip("ABCD", (26, 14, 12, 70)):
        ws.column_dimensions[col].width = width

    s = wb.create_sheet("Liabilities")
    s.append([f"Liabilities and funding ratio ({ccy})"])
    s["A1"].font = BOLD
    s.append(["Each year's pension discounted at that year's rate; "
              + ("the flat rate on the Inputs sheet." if x.flat_rate is not None else "blue rates come from the ECB curve.")])
    s.append([])
    s.append(["Year t", "Payment", "Discount rate z_t", "Discount factor", "Present value", "t x C / (1 + z_t)^(t+1)"])  # row 4
    for c in s[4]:
        c.font = BOLD
    for t, z in enumerate(x.zeros, start=1):
        r = 4 + t
        s.append([t, "=AnnualPayment", "=DiscountRate" if x.flat_rate is not None else z,
                  f"=1/(1+C{r})^A{r}", f"=B{r}*D{r}", f"=A{r}*B{r}/(1+C{r})^(A{r}+1)"])
        s[f"C{r}"].number_format = PCT
        if x.flat_rate is None:
            s[f"C{r}"].font = INPUT
        for c in "BEF":
            s[f"{c}{r}"].number_format = NUM
        s[f"D{r}"].number_format = "0.0000"
    s.append([])
    summary = [
        ("Liabilities, present value", f"=SUM(E5:E{last})", NUM, "PVL"),
        ("Liability modified duration", f"=SUM(F5:F{last})/PVL", YEARS_FMT, "DurL"),
        ("Funding ratio (dekkingsgraad)", "=Assets/PVL", PCT, "FundingRatio"),
        ("Interest-rate hedge ratio", "=Assets*AssetDuration/(PVL*DurL)", PCT, None),
    ]
    for label, formula, fmt, name in summary:
        s.append([label, formula])
        s.cell(s.max_row, 2).number_format = fmt
        if name:
            _name(wb, name, f"Liabilities!$B${s.max_row}")
    s.cell(s.max_row - 1, 1).font = BOLD

    s.append([])
    s.append(["Rates move", "Assets", "Liabilities", "Funding ratio"])
    for c in s[s.max_row]:
        c.font = BOLD
    years, pays, rates = f"$A$5:$A${last}", f"$B$5:$B${last}", f"$C$5:$C${last}"
    for dr in RATE_SHOCKS:
        r = s.max_row + 1
        # assets: first order, by their duration; liabilities: every payment re-discounted at its shifted rate
        s.append([dr, f"=Assets*(1-AssetDuration*A{r})", f"=SUMPRODUCT({pays}/(1+{rates}+A{r})^{years})", f"=B{r}/C{r}"])
        s[f"A{r}"].number_format = '+0.00%;-0.00%;"No change"'
        s[f"B{r}"].number_format = s[f"C{r}"].number_format = NUM
        s[f"D{r}"].number_format = PCT
    s.append(["Shocks move every year's rate by the same amount (a parallel shift)."])

    s.append([])
    s.append(["FinanceLab funding ratio at the downloaded inputs", x.funding.funding_ratio])
    r = s.max_row
    s[f"B{r}"].font, s[f"B{r}"].number_format = INPUT, PCT  # pasted from the app: doesn't move with the inputs
    s.append(["Check", f'=IF(ABS(FundingRatio-B{r})<0.000005,"OK: matches FinanceLab",'
                       '"Differs: inputs changed since download, or a formula was edited")'])
    s.column_dimensions["A"].width = 46
    for col in "BCDEF":
        s.column_dimensions[col].width = 18
    return wb

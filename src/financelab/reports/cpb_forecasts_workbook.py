"""CPB forecast accuracy as an Excel workbook with live formulas: one sheet per variable and horizon.

Forecast, first-published outcome and the naive forecast are typed in (blue); errors, ME, MAE, RMSE and Theil's U
are formulas. A missing value is a blank cell, never 0. FinanceLab's own answer sits next to each figure with a Check.
The formulas mirror core.macro.forecast_errors and theil_u.
"""

from openpyxl import Workbook

from financelab.reports.dcf_workbook import BOLD, INPUT, PCT
from financelab.services.macro import ForecastTrack

HEAD = 5  # header row of the year table


def _sheet_name(t: ForecastTrack) -> str:
    return f"{t.variable} {'current year' if t.horizon == 0 else 'next year'}"[:31]


def cpb_forecasts_workbook(tracks: list[ForecastTrack], source: str) -> Workbook:
    wb = Workbook()
    wb.remove(wb.active)
    for t in tracks:
        s = wb.create_sheet(_sheet_name(t))
        s.append([f"CPB September forecast of {t.variable}, {'current' if t.horizon == 0 else 'next'} year, vs the outcome"])
        s["A1"].font = BOLD
        s.append(["Blue = input, black = formula. Error = outcome - forecast; outcomes as first published (real time)."])
        s.append([f"Naive forecast = last full year's outcome known at the round. {source}"])
        s.append([])
        s.append(["Year", "CPB forecast", "Outcome (first published)", "Error", "|Error|", "Naive forecast",
                  "Naive error, same years", "CPB error, same years"])
        for c in s[HEAD]:
            c.font = BOLD
        first = HEAD + 1
        for i, r in enumerate(t.rows, start=first):
            s.append([r.year, r.forecast.value, r.outcome_first.value,
                      f'=IF(AND(ISNUMBER(B{i}),ISNUMBER(C{i})),C{i}-B{i},"")', f'=IF(D{i}="","",ABS(D{i}))',
                      r.naive.value,
                      f'=IF(AND(ISNUMBER(B{i}),ISNUMBER(C{i}),ISNUMBER(F{i})),C{i}-F{i},"")',
                      f'=IF(AND(ISNUMBER(B{i}),ISNUMBER(C{i}),ISNUMBER(F{i})),C{i}-B{i},"")'])
            for col in "BCF":
                s[f"{col}{i}"].font = INPUT
            for col in "BCDEFGH":
                s[f"{col}{i}"].number_format = PCT
        last = first + len(t.rows) - 1
        rng = lambda col: f"{col}{first}:{col}{last}"

        top = last + 2
        s.cell(top, 1, "Figure").font = BOLD
        for col, label in ((2, "Excel"), (3, "FinanceLab"), (4, "Check"), (5, "Formula")):
            s.cell(top, col, label).font = BOLD
        f, n, u = t.stats_first.value, t.naive_stats.value, t.theil_u.value
        figures = [  # (label, formula, FinanceLab value, format, explanation)
            ("Years with forecast and outcome (n)", f"=COUNT({rng('D')})", f.count if f else None, "0", "count of errors"),
            ("Mean error (ME)", f"=AVERAGE({rng('D')})", f.mean_error if f else None, PCT, "bias: > 0 = CPB too low"),
            ("Mean absolute error (MAE)", f"=AVERAGE({rng('E')})", f.mean_absolute_error if f else None, PCT, "mean |error|"),
            ("RMSE", f"=SQRT(SUMSQ({rng('D')})/COUNT({rng('D')}))", f.rmse if f else None, PCT, "sqrt(mean error²)"),
            ("RMSE, naive, same years", f"=SQRT(SUMSQ({rng('G')})/COUNT({rng('G')}))", n.rmse if n else None, PCT,
             "years where CPB and naive both exist"),
            ("RMSE, CPB, same years", f"=SQRT(SUMSQ({rng('H')})/COUNT({rng('H')}))", None, PCT, "the numerator of U"),
            ("Theil's U", f"=B{top + 6}/B{top + 5}", u, "0.00", "RMSE(CPB) / RMSE(naive); < 1 = CPB beats no change"),
        ]
        for i, (label, formula, value, fmt, why) in enumerate(figures, start=top + 1):
            s.append([label, formula, value, f'=IF(ISNUMBER(C{i}),IF(ABS(B{i}-C{i})<0.00005,"OK","CHECK"),"n/a")', why])
            s.cell(i, 2).number_format = s.cell(i, 3).number_format = fmt
            s.cell(i, 3).font = INPUT
        for col, width in zip("ABCDEFGH", (36, 14, 14, 10, 12, 14, 14, 14)):
            s.column_dimensions[col].width = width
    return wb

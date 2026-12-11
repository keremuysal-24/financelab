"""Football field as an Excel sheet: the ranges as a table and a native Excel bar chart, ready for a slide.

Low / mid / high per method come from FinanceLab (blue: pasted values, with how each range is built);
the bar length is a formula (high - low), so a range edited by hand redraws the chart.
"""

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference

from financelab.reports.dcf_workbook import BOLD, INPUT, NUM
from financelab.services.football_field import FootballField


def football_field_workbook(f: FootballField) -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = "Football field"
    ws.append([f"{f.name} ({f.ticker}): value per share by method, {f.currency}", None, None, None, None, f"as of {f.as_of}"])
    ws["A1"].font = BOLD
    ws.append(["Method", "Low", "Mid", "High", "Bar length", "How the range is built"])
    for c in ws[2]:
        c.font = BOLD
    for b in f.bars:
        v = b.band.value
        r = ws.max_row + 1
        if v is None:
            ws.append([b.label, None, None, None, None, f"not available: {b.band.missing_reason}"])
            continue
        ws.append([b.label, v.low.amount, v.mid.amount if v.mid else None, v.high.amount, f"=D{r}-B{r}", b.basis])
        for col in "BCD":
            ws[f"{col}{r}"].font, ws[f"{col}{r}"].number_format = INPUT, NUM
        ws[f"E{r}"].number_format = NUM
    last = ws.max_row
    ws.append([])
    p = f.price
    ws.append(["Share price", p.value.amount if p.value else None, None, None, None, p.source or p.missing_reason])
    ws[f"B{last + 2}"].font, ws[f"B{last + 2}"].number_format = INPUT, NUM
    ws.append(["Illustrative model output, not investment advice. Blue = value from FinanceLab, black = formula."])

    # Stacked horizontal bars: an invisible "low" segment, then the visible high - low on top of it.
    chart = BarChart()
    chart.type, chart.grouping, chart.overlap = "bar", "stacked", 100
    chart.title = f"{f.ticker} value per share ({f.currency})"
    chart.add_data(Reference(ws, min_col=2, min_row=2, max_row=last), titles_from_data=True)
    chart.add_data(Reference(ws, min_col=5, min_row=2, max_row=last), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=3, max_row=last))
    chart.series[0].graphicalProperties.noFill = True
    chart.series[0].graphicalProperties.line.noFill = True
    chart.y_axis.scaling.orientation = "minMax"
    chart.x_axis.scaling.orientation = "maxMin"  # first method on top, as on the web chart
    chart.legend = None
    chart.width, chart.height = 18, 2 + 1.6 * (last - 2)
    ws.add_chart(chart, f"A{last + 6}")
    for col, width in zip("ABCDEF", (28, 14, 14, 14, 14, 70)):
        ws.column_dimensions[col].width = width
    return wb

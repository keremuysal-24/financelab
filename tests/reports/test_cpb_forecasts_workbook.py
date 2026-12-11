from decimal import Decimal as D

from financelab.core.macro import forecast_errors, theil_u
from financelab.core.values import Provenance, Tagged
from financelab.reports.cpb_forecasts_workbook import cpb_forecasts_workbook
from financelab.services.macro import ForecastRow, ForecastTrack


def _t(v, p=Provenance.SOURCED):
    return Tagged(v, p, "test") if v is not None else Tagged(None, p, "test", missing_reason="not realised yet")


def test_cpb_workbook_formulas_and_blanks():
    # illustrative: forecasts 2%, 2%, 2%; outcomes 3%, 1%, not yet; naive 1%, 3%, 2%
    # errors +1%, -1% -> n 2, ME 0, MAE 1%, RMSE 1%; naive errors +2%, -2% -> RMSE 2%; Theil's U = 1/2 = 0.5
    data = [(2001, "0.02", "0.03", "0.01"), (2002, "0.02", "0.01", "0.03"), (2003, "0.02", None, "0.02")]
    rows = [ForecastRow(y, _t(D(f), Provenance.ESTIMATED), _t(o and D(o)), _t(o and D(o)), _t(None), _t(None),
                        _t(D(n), Provenance.ESTIMATED), _t(None)) for y, f, o, n in data]
    stats = forecast_errors([(D("0.02"), D("0.03")), (D("0.02"), D("0.01"))])
    naive = forecast_errors([(D("0.01"), D("0.03")), (D("0.03"), D("0.01"))])
    assert (stats.value.mean_error, stats.value.rmse, naive.value.rmse) == (0, D("0.01"), D("0.02"))
    track = ForecastTrack("GDP volume growth", 0, rows, stats, stats, naive, theil_u(stats.value.rmse, naive.value.rmse))

    s = cpb_forecasts_workbook([track], "Source: test")["GDP volume growth current year"]
    assert [c.value for c in s[6]][:3] == [2001, D("0.02"), D("0.03")]
    assert s["C8"].value is None  # not realised yet: blank, never 0
    assert s["D6"].value == '=IF(AND(ISNUMBER(B6),ISNUMBER(C6)),C6-B6,"")'
    labels = {s.cell(r, 1).value: r for r in range(10, s.max_row + 1)}
    u = labels["Theil's U"]
    assert s.cell(u, 2).value == f"=B{u - 1}/B{u - 2}" and s.cell(u, 3).value == D("0.5")
    assert s.cell(labels["RMSE"], 2).value == "=SQRT(SUMSQ(D6:D8)/COUNT(D6:D8))"
    assert s.cell(labels["Years with forecast and outcome (n)"], 3).value == 2

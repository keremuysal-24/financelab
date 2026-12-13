import base64
import os
from datetime import date
from decimal import Decimal

import base64
import pytest

from fastapi.testclient import TestClient

from financelab.api.app import app

client = TestClient(app)


def test_returns_hand_checkable_as_strings():
    # illustrative: 100 -> 121 over 2 years → 0.21 simple, 0.1 CAGR
    r = client.post("/api/returns", json={"start": "100", "end": "121", "years": "2", "currency": "USD"})
    assert r.status_code == 200
    body = r.json()
    assert body["simple_return"] == {"value": "0.21", "display": "21.00%", "provenance": "CALCULATED", "missing_reason": None}
    assert body["cagr"]["value"] == "0.1"  # a string, so the browser never sees a float


def test_returns_missing_keeps_reason():
    r = client.post("/api/returns", json={"start": "100", "end": "110", "years": "0", "currency": "USD"})
    assert r.json()["cagr"] == {"value": None, "display": None, "provenance": "CALCULATED", "missing_reason": "holding period must be positive"}


def test_returns_bad_input_is_422_with_message():
    r = client.post("/api/returns", json={"start": "1,000", "end": "1", "years": "1", "currency": "USD"})
    assert r.status_code == 422
    assert "not a number" in r.json()["detail"]



def test_xirr_hand_checkable_as_strings():
    # illustrative: 100 in, 100 more after a year, worth 231 after two: 10% a year
    flows = [{"date": "2021-01-01", "amount": "-100"}, {"date": "2022-01-01", "amount": "-100"}, {"date": "2023-01-01", "amount": "231"}]
    r = client.post("/api/returns/xirr", json={"flows": flows, "currency": "USD"})
    assert r.status_code == 200
    assert r.json()["xirr"] == {"value": "0.1", "display": "10.00%", "provenance": "CALCULATED", "missing_reason": None}


def test_xirr_missing_keeps_reason():
    flows = [{"date": "2021-01-01", "amount": "-100"}]
    r = client.post("/api/returns/xirr", json={"flows": flows, "currency": "USD"})
    assert r.json()["xirr"]["missing_reason"] == "need at least two dated cash flows"


def test_xirr_bad_row_is_422_naming_the_row():
    flows = [{"date": "2021-01-01", "amount": "-100"}, {"date": "soon", "amount": "121"}]
    r = client.post("/api/returns/xirr", json={"flows": flows, "currency": "USD"})
    assert r.status_code == 422
    assert r.json()["detail"].startswith("Row 2:")

def test_real_return_hand_checkable_as_strings():
    # illustrative: 10.25% nominal, 5% inflation -> 1.1025 / 1.05 - 1 = 5%
    r = client.post("/api/returns/real", json={"nominal": "10.25", "inflation": "5"})
    assert r.status_code == 200
    assert r.json()["real_return"] == {"value": "0.05", "display": "5.00%", "provenance": "CALCULATED", "missing_reason": None}


def test_real_return_bad_input_is_422_naming_the_field():
    r = client.post("/api/returns/real", json={"nominal": "10,25", "inflation": "5"})
    assert r.status_code == 422
    assert r.json()["detail"].startswith("Nominal return:")


DCF = {"fcffs": "110 121", "wacc": "10", "growth": "0", "net_debt": "200", "minority_interest": "0", "diluted_shares": "100", "currency": "EUR"}


def test_dcf_hand_checkable_as_strings():
    # illustrative: PV 100 + 100, PV(TV) 1000 → EV 1200, equity 1000, 10 per share, TV share 83.33%
    body = client.post("/api/valuation/dcf", json=DCF).json()
    assert body["pv_fcffs"] == [{"value": "100", "display": "100.00"}] * 2
    assert body["enterprise_value"] == {"value": "1200", "display": "1,200.00"}
    assert body["value_per_share"]["value"] == "10"
    assert body["terminal_share_of_ev"]["display"] == "83.33%"
    assert body["provenance"] == "CALCULATED" and body["missing_reason"] is None


def test_dcf_missing_keeps_reason():
    body = client.post("/api/valuation/dcf", json=DCF | {"growth": "10"}).json()
    assert body["enterprise_value"] is None and "growth must be below" in body["missing_reason"]


def test_dcf_bad_input_is_422_with_message():
    r = client.post("/api/valuation/dcf", json=DCF | {"wacc": "ten"})
    assert r.status_code == 422 and "WACC" in r.json()["detail"]


def test_macro_inflation_without_db_session_is_404(monkeypatch):
    from financelab.api import app as api

    def none_loaded(session):
        raise LookupError("no Dutch CPI loaded yet")

    monkeypatch.setattr(api, "dutch_inflation", none_loaded)
    app.dependency_overrides[api.get_session] = lambda: None
    try:
        r = client.get("/api/macro/inflation")
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 404 and "no Dutch CPI" in r.json()["detail"]


def test_macro_period_inflation_as_strings(monkeypatch):
    from financelab.api import app as api
    from financelab.core.macro import period_inflation

    # illustrative index: 100 -> 121 over 24 months = 21% total, 10% a year
    index = {date(2020, 1, 1): Decimal("100"), date(2022, 1, 1): Decimal("121")}
    monkeypatch.setattr(api, "dutch_period_inflation",
                        lambda session, s, e: ("CBS test", period_inflation(index, date(2020, 1, 1), date(2022, 1, 1))))
    app.dependency_overrides[api.get_session] = lambda: None
    try:
        body = client.get("/api/macro/inflation/period", params={"start": "2020-01", "end": "2022-01"}).json()
    finally:
        app.dependency_overrides.clear()
    assert body["months"] == 24 and body["source"] == "CBS test"
    assert body["total"]["value"] == "0.21" and body["per_year"]["display"] == "10.00%"


def test_portfolio_risk_rejects_bad_inputs():
    assert client.get("/api/portfolio/risk", params={"symbol": "X", "years": 0}).status_code == 422
    r = client.get("/api/portfolio/risk", params={"symbol": "X", "risk_free": "4,5"})
    assert r.status_code == 422 and "Risk-free rate" in r.json()["detail"]
    r = client.get("/api/portfolio/risk", params={"symbol": "X", "confidence": "100"})
    assert r.status_code == 422 and "Confidence" in r.json()["detail"]


def test_macro_real_policy_rate_as_strings(monkeypatch):
    from financelab.api import app as api
    from financelab.core.values import Provenance, Tagged
    from financelab.services.macro import RealPolicyRate

    # illustrative: 2% deposit rate, 2.5% expected inflation
    t = lambda v, p=Provenance.SOURCED: Tagged(Decimal(v), p, source="test")
    fake = RealPolicyRate(date(2030, 1, 1), t("0.02"), t("0.025"), t("-0.004878", Provenance.CALCULATED))
    monkeypatch.setattr(api, "euro_real_policy_rate", lambda session, today: fake)
    app.dependency_overrides[api.get_session] = lambda: None
    try:
        body = client.get("/api/macro/real-policy-rate").json()
    finally:
        app.dependency_overrides.clear()
    assert body["policy_rate"]["value"] == "0.02" and body["real_rate"]["display"] == "-0.49%"
    assert body["expected_inflation"]["source"] == "test" and body["as_of"] == "2030-01-01"


def test_nl_vs_euro_area_as_strings(monkeypatch):
    # illustrative: NL 3.0% vs euro area 2.5% -> "+0.5 pp"
    from financelab.api import app as api
    from financelab.core.values import Provenance, Tagged
    from financelab.services.macro import Comparison, ComparisonPoint
    t = lambda v, p=Provenance.SOURCED: Tagged(Decimal(v), p, "test")
    fake = [Comparison("Inflation (HICP, y/y)", "monthly", "test", date(2030, 1, 1), t("0.03"), t("0.025"),
                       t("0.005", Provenance.CALCULATED), [ComparisonPoint(date(2030, 1, 1), Decimal("0.03"), Decimal("0.025"))])]
    monkeypatch.setattr(api, "nl_vs_euro_area", lambda session: fake)
    app.dependency_overrides[api.get_session] = lambda: None
    try:
        body = client.get("/api/macro/nl-vs-euro-area").json()
    finally:
        app.dependency_overrides.clear()
    assert body[0]["nl"]["display"] == "3.0%" and body[0]["gap"]["display"] == "+0.5 pp"
    assert body[0]["history"] == [{"period": "2030-01-01", "nl": "0.03", "euro_area": "0.025"}]


def test_taylor_rule_inputs_and_errors(monkeypatch):
    from financelab.api import app as api
    seen = {}

    def fake(session, today, neutral, gap, measure, high):
        seen.update(neutral=neutral, gap=gap, measure=measure, high=high)
        raise ValueError("Output gap: 'x' is not a number")
    monkeypatch.setattr(api, "taylor_vs_ecb", fake)
    app.dependency_overrides[api.get_session] = lambda: None
    try:
        r = client.get("/api/macro/taylor-rule?neutral_rate=1&output_gap=x&measure=core&neutral_rate_high=2")
    finally:
        app.dependency_overrides.clear()
    assert seen == {"neutral": "1", "gap": "x", "measure": "core", "high": "2"} and r.status_code == 422 and "Output gap" in r.json()["detail"]


def test_debt_dynamics_display_and_errors(monkeypatch):
    from financelab.api import app as api
    from financelab.services.macro import DebtHistoryYear
    # illustrative history row (guide 7.7): r 3%, g 4%, snowball -0.5769 points
    row = DebtHistoryYear(2999, Decimal("0.594231"), Decimal("0.03"), Decimal("0.04"), Decimal("-0.01"), Decimal(0),
                          Decimal("-0.005769"), Decimal("-0.005769"), Decimal(0))
    assert api._jsonable(row)["snowball"]["display"] == "-0.58 pp"
    assert api._jsonable(row)["debt_ratio"]["display"] == "59.42%"
    app.dependency_overrides[api.get_session] = lambda: None
    try:
        r = client.get("/api/macro/debt-dynamics?geo=XX")
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 422 and "Country" in r.json()["detail"]


def test_cpb_forecast_errors_display_in_points():
    from financelab.api import app as api
    from financelab.core.macro import forecast_errors, theil_u
    from financelab.services.macro import ForecastTrack
    # illustrative: forecast 2.0%, outcome 3.0% -> ME "+1.00 pp"
    stats = forecast_errors([(Decimal("0.02"), Decimal("0.03"))])
    u = theil_u(Decimal("0.01"), Decimal("0.02"))  # CPB RMSE 1 point vs naive 2 points -> U 0.50
    body = api._jsonable(ForecastTrack("GDP volume growth", 0, [], stats, stats, stats, u))
    assert body["stats_first"]["value"]["mean_error"]["display"] == "+1.00 pp" and body["stats_first"]["value"]["count"] == 1
    assert body["theil_u"]["display"] == "0.50"


def _fake_valuation(dcf_result):
    from types import SimpleNamespace

    from financelab.core.values import Money, Provenance, Tagged
    eur = lambda x: Money(Decimal(x), "EUR")  # noqa: E731
    sourced = lambda v: Tagged(v, Provenance.SOURCED, source="annual report 2025 (illustrative)")  # noqa: E731
    return SimpleNamespace(
        ticker="EXA.AS", name="Example NV", currency="EUR", as_of=date(2026, 12, 9), elapsed_years=Decimal(0),
        forecast=Tagged([eur("100"), eur("100")], Provenance.ESTIMATED, source="driver forecast"),
        wacc=Tagged(Decimal("0.10"), Provenance.ASSUMPTION, source="your input"),
        terminal_growth=Tagged(Decimal("0"), Provenance.ASSUMPTION, source="your input"),
        net_debt=sourced(eur("200")), minority_interest=sourced(eur("0")), associates=sourced(eur("0")),
        diluted_shares=sourced(Decimal("10")), dcf=dcf_result,
    )


def _post_xlsx(monkeypatch, valuation):
    from financelab.api import app as api
    monkeypatch.setattr(api, "value_company", lambda session, ticker, ov, today: valuation)
    app.dependency_overrides[api.get_session] = lambda: None
    try:
        return client.post("/api/companies/EXA.AS/valuation.xlsx", json={"mid_year": False})
    finally:
        app.dependency_overrides.clear()


def test_valuation_xlsx_downloads_the_workbook(monkeypatch):
    from io import BytesIO

    from openpyxl import load_workbook

    from financelab.core.valuation import dcf
    from financelab.core.values import Money
    eur = lambda x: Money(Decimal(x), "EUR")  # noqa: E731
    result = dcf([eur("100"), eur("100")], Decimal("0.10"), Decimal("0"), eur("200"), eur("0"), Decimal("10"))
    r = _post_xlsx(monkeypatch, _fake_valuation(result))
    assert r.status_code == 200
    assert r.headers["content-disposition"] == 'attachment; filename="EXA-AS-dcf-2026-12-09.xlsx"'
    wb = load_workbook(BytesIO(r.content))
    assert wb.sheetnames == ["Inputs", "DCF", "Sensitivity"]
    rows = {row[0].value: row for row in wb["DCF"].iter_rows() if row[0].value}
    assert rows["FinanceLab value per share"][1].value == 80  # the hand example: (1,000 - 200) / 10


def test_valuation_xlsx_without_a_dcf_is_409_with_the_reason(monkeypatch):
    from financelab.core.values import Provenance, Tagged
    missing = Tagged(None, Provenance.CALCULATED, missing_reason="needs input: price")
    r = _post_xlsx(monkeypatch, _fake_valuation(missing))
    assert r.status_code == 409 and r.json()["detail"] == "no DCF value to export: needs input: price"


def test_scenarios_xlsx_downloads_the_workbook(monkeypatch):
    from io import BytesIO

    from openpyxl import load_workbook

    from financelab.api import app as api
    from tests.reports.test_scenarios_workbook import inputs
    v, cases = inputs()  # the illustrative hand example: bear / base / bull = 194.40 / 220 / 246.40
    monkeypatch.setattr(api, "value_company", lambda session, ticker, ov, today: v)
    monkeypatch.setattr(api, "dcf_scenarios", lambda session, ticker, ov, today, g, m: cases)
    app.dependency_overrides[api.get_session] = lambda: None
    try:
        r = client.post("/api/companies/EXA.AS/scenarios.xlsx", json={"growth_shift": "2", "margin_shift": "2"})
        bad = client.post("/api/companies/EXA.AS/scenarios.xlsx", json={"growth_shift": "-2"})
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 200 and "EXA-AS-scenarios-2026-12-11.xlsx" in r.headers["content-disposition"]
    ws = load_workbook(BytesIO(r.content))["Scenarios"]
    assert [c.value for c in ws[next(c.row for c in ws["A"] if c.value == "Case")]][:4] == ["Case", "Bear", "Base", "Bull"]
    assert bad.status_code == 422


def test_portfolio_min_variance_as_strings(monkeypatch):
    from financelab.api import app as api
    from financelab.core.values import Provenance, Tagged
    from financelab.services.risk import AssetWeight, MinimumVariance

    c = lambda v: Tagged(Decimal(v), Provenance.CALCULATED)  # illustrative: the uncorrelated 10% / 20% example
    fake = MinimumVariance(date(2030, 1, 1), date(2031, 1, 1), 52,
                           [AssetWeight("A", c("0.8"), c("0.1")), AssetWeight("B", c("0.2"), c("0.2"))], c("0.0894"))
    seen = {}
    monkeypatch.setattr(api, "minimum_variance", lambda session, symbols, today, years: seen.update(s=symbols) or fake)
    app.dependency_overrides[api.get_session] = lambda: None
    try:
        body = client.get("/api/portfolio/min-variance", params={"symbols": "A, b"}).json()
        assert client.get("/api/portfolio/min-variance", params={"symbols": "A,B", "years": 0}).status_code == 422
    finally:
        app.dependency_overrides.clear()
    assert seen["s"] == ["A", " b"]  # the service trims and upper-cases
    assert body["assets"][0]["weight"] == {**body["assets"][0]["weight"], "value": "0.8", "display": "80.00%"}
    assert body["portfolio_volatility"]["display"] == "8.94%"


@pytest.mark.skipif(bool(os.environ.get("DATABASE_URL")), reason="checks the no-database path")
def test_endpoint_needing_the_database_is_503_without_one():
    r = TestClient(app).get("/api/data/inventory")
    assert r.status_code == 503 and "DATABASE_URL" in r.json()["detail"]


def test_twr_vs_mwr_as_strings():
    # illustrative: fund +50% then -20%, 100 added before the bad year (tests/core/test_returns.py)
    rows = [{"date": "2021-01-01", "value": "0", "flow": "100"}, {"date": "2022-01-01", "value": "150", "flow": "100"},
            {"date": "2023-01-01", "value": "200"}]
    r = TestClient(app).post("/api/returns/twr-vs-mwr", json={"rows": rows, "currency": "EUR"})
    assert r.status_code == 200
    out = r.json()
    assert out["twr_total"]["display"] == "20.00%" and out["twr"]["display"] == "9.54%"
    assert out["mwr"]["display"] == "0.00%" and out["gap"]["display"] == "-9.54%"


def test_twr_vs_mwr_bad_row_is_422():
    rows = [{"date": "2021-13-01", "value": "0", "flow": "100"}, {"date": "2022-01-01", "value": "150"}]
    r = TestClient(app).post("/api/returns/twr-vs-mwr", json={"rows": rows, "currency": "EUR"})
    assert r.status_code == 422 and "Row 1" in r.json()["detail"]


def test_spending_analyze_as_strings():
    # the made-up statement in tests/ingestion/test_camt.py: rent 800 out ("Huur" -> Housing by the default rules), salary
    # 2,000 in -> savings rate 60%; Housing budget 700 -> 100 over
    from tests.ingestion.test_camt import STATEMENT
    r = TestClient(app).post("/api/spending/analyze", json={"statement": STATEMENT.decode(), "budgets": {"Housing": "700"}})
    assert r.status_code == 200
    jan = r.json()["months"][0]
    assert jan["summary"]["savings_rate"]["display"] == "60.00%" and jan["summary"]["spending"]["value"] == "800"
    assert jan["budget"][0]["remaining"] == {"value": "-100", "display": "-100.00", "currency": "EUR"}


def test_spending_analyze_takes_an_xls_as_base64():
    # tests/ingestion/abn_sample.xls (illustrative): savings rate 1,950 / 2,000 = 97.5%
    from tests.ingestion.test_abn_xls import SAMPLE
    r = TestClient(app).post("/api/spending/analyze", json={"file_base64": base64.b64encode(SAMPLE).decode()})
    assert r.status_code == 200 and r.json()["months"][0]["summary"]["savings_rate"]["display"] == "97.50%"
    bad = TestClient(app).post("/api/spending/analyze", json={"file_base64": "not base64!"})
    assert bad.status_code == 422


def test_spending_analyze_takes_user_rules_and_reports_coverage():
    from tests.ingestion.test_camt import STATEMENT
    r = TestClient(app).post("/api/spending/analyze", json={"statement": STATEMENT.decode(), "rules": [["Rent", "verhuurder"]]})
    body = r.json()
    assert r.status_code == 200 and body["categorised_share"]["display"] == "100.00%" and body["categories"][0] == "Rent"
    assert body["uncategorised_payees"] == []


def test_spending_analyze_returns_groups():
    # the made-up statement: rent 800 is the only spending -> Housing & utilities, 100%, all fixed; one month, no average
    from tests.ingestion.test_camt import STATEMENT
    jan = TestClient(app).post("/api/spending/analyze", json={"statement": STATEMENT.decode()}).json()["months"][0]["groups"]
    (g,) = jan["groups"]
    assert (g["group"], g["kind"], g["amount"]["value"], g["share"]["display"]) == ("Housing & utilities", "fixed", "800", "100.00%")
    assert g["average_3m"]["value"] is None and jan["fixed_share"]["display"] == "100.00%"


def test_spending_analyze_rejects_non_xml():
    r = TestClient(app).post("/api/spending/analyze", json={"statement": "date,amount\n2026-01-01,-5"})
    assert r.status_code == 422 and "not an XML or .xls file" in r.json()["detail"]


def test_football_field_xlsx_downloads(monkeypatch):
    from io import BytesIO

    from openpyxl import load_workbook

    from financelab.api import app as api
    from financelab.core.values import Money, Provenance, Tagged
    from financelab.services.football_field import Band, Bar, FootballField
    eur = lambda x: Money(Decimal(x), "EUR")  # noqa: E731
    f = FootballField("EXA.AS", "Example NV (illustrative)", date(2026, 12, 11), Tagged(eur(95), Provenance.SOURCED, source="close (illustrative)"),
                      "EUR", [Bar("DCF", "WACC ±1", Tagged(Band(eur(80), eur(100), eur(120)), Provenance.CALCULATED))])
    monkeypatch.setattr(api, "football_field", lambda *a: f)
    app.dependency_overrides[api.get_session] = lambda: None
    try:
        r = client.post("/api/companies/EXA.AS/football-field.xlsx", json={"peers": []})
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 200 and "EXA-AS-football-field-2026-12-11.xlsx" in r.headers["content-disposition"]
    assert load_workbook(BytesIO(r.content))["Football field"]["D3"].value == 120


def test_sotp_as_strings(monkeypatch):
    # Guide 6.6 hand example, illustrative: segment values 800 and 600 -> 95.00 per share
    from financelab.api import app as api
    from financelab.core.valuation import BridgeLine, Segment, claim, sotp
    from financelab.core.values import Money, Provenance, Tagged
    from financelab.services.sotp import SOTP
    eur = lambda x: Money(Decimal(x), "EUR")  # noqa: E731
    a = lambda x: Tagged(eur(x), Provenance.ASSUMPTION, source="illustrative")  # noqa: E731
    segs = [Segment("A", eur(100), Decimal(8)), Segment("B", eur(50), Decimal(12))]
    r = sotp(segs, [claim("net_debt", a(400)), claim("minority_interest", a(100)), BridgeLine("associates", a(50))], Decimal(10))
    out = SOTP("EXA.AS", "Example NV", "EUR", date(2026, 12, 11), segs, r, a(90), Tagged(None, Provenance.CALCULATED, missing_reason="n/a"))
    monkeypatch.setattr(api, "value_sotp", lambda *args: out)
    app.dependency_overrides[api.get_session] = lambda: None
    try:
        body = client.post("/api/companies/EXA.AS/sotp", json={"segments": []}).json()
    finally:
        app.dependency_overrides.clear()
    v = body["result"]["value"]
    assert v["segment_values"][0] == ["A", {"value": "800", "display": "800.00", "currency": "EUR"}]
    assert v["bridge"]["value_per_share"]["value"] == "95"


def test_attribution_as_strings():
    # Guide 8.9b, illustrative: allocation 0.40% + selection 0.00% + interaction 0.40% = active 0.80%
    r = client.post("/api/portfolio/attribution", json={"rows": "Tech, 60, 10, 50, 8\nEnergy, 40, 2, 50, 4"})
    v = r.json()["value"]
    assert (v["allocation"]["display"], v["selection"]["display"], v["active_return"]["display"]) == ("0.40%", "0.00%", "0.80%")
    assert v["sectors"][0]["effect"]["display"] == "2.00%" and v["reconciles"] is True
    assert client.post("/api/portfolio/attribution", json={"rows": "Tech, 60, 10"}).status_code == 422


def test_stress_as_strings():
    # Guide 8.8b, illustrative: funding ratio 100% -> 81.94% under -20% equities, +100 bp, EUR/USD +25%
    body = dict(equities="60", usd_share="50", bonds="40", bond_duration="5", payment="110", years="1", rate="10",
                equity_shock="-20", rate_shock="100", eurusd_shock="25")
    out = client.post("/api/portfolio/stress", json=body).json()["value"]
    assert [o["scenario"] for o in out] == ["base", "combined", "equities only", "rates only", "EUR/USD only"]
    assert out[1]["funding_ratio"]["display"] == "81.94%" and out[1]["equities"]["value"] == "43.2"
    assert client.post("/api/portfolio/stress", json=body | {"years": "1.5"}).status_code == 422


def test_risk_xlsx_rejects_bad_confidence_before_loading():
    r = client.get("/api/portfolio/risk.xlsx", params={"symbol": "KO", "confidence": "40"})
    assert r.status_code == 422 and "Confidence" in r.json()["detail"]


def test_comps_typed_shares_validation():
    r = client.post("/api/companies/X/comps", json={"peers": [], "shares": {"X": "-5"}})
    assert r.status_code == 422 and "above 0" in r.json()["detail"]


def test_spending_xlsx_has_formulas_and_a_check_row():
    from io import BytesIO

    from openpyxl import load_workbook

    from tests.ingestion.test_camt import STATEMENT
    r = TestClient(app).post("/api/spending/analyze.xlsx", json={"statement": STATEMENT.decode()})
    assert r.status_code == 200
    wb = load_workbook(BytesIO(r.content))
    assert wb.sheetnames == ["Transactions", "Groups", "Summary", "Notes"]
    g = wb["Groups"]
    rows = {g[f"A{i}"].value: i for i in range(1, g.max_row + 1)}
    housing = rows["Housing & utilities"]
    assert g[f"C{housing}"].value.startswith("=SUMIFS(Transactions!$J:$J")
    assert g[f"C{rows['FinanceLab total (pasted)']}"].value == 800  # rent, the statement's only spending
    assert g[f"C{rows['Check: total − FinanceLab (should be 0.00)']}"].value.startswith("=ROUND(")
    assert wb["Summary"]["E2"].value.startswith("=IF(B2>0")


def test_spending_xlsx_never_turns_bank_text_into_a_formula():
    from datetime import date
    from io import BytesIO

    from openpyxl import load_workbook

    from financelab.core.spending import Transaction
    from financelab.core.values import Money
    from financelab.reports.spending_workbook import spending_workbook
    from financelab.services.spending import Row
    from tests.ingestion.test_camt import STATEMENT
    from financelab.services.spending import analyze_statement
    report = analyze_statement(STATEMENT)
    evil = Transaction(date(2026, 1, 3), Money(Decimal("-5"), "EUR"), '=HYPERLINK("http://x","y")', "=1+1")
    buf = BytesIO()
    spending_workbook(report, [Row(evil, "=2+2", "spending", "Other", "variable")]).save(buf)
    ws = load_workbook(BytesIO(buf.getvalue()))["Transactions"]
    assert [ws[f"{c}2"].data_type for c in "CDF"] == ["s", "s", "s"]
    assert ws["C2"].value == '=HYPERLINK("http://x","y")'  # kept as text, shown as typed


def test_qoe_hand_example_as_strings():
    # Illustrative: 1,000 + 150 - 50 + 100 = 1,200; peg 120, closing 90 -> -30
    r = client.post("/api/valuation/qoe", json={
        "reported_ebitda": "1000", "source": "test",
        "adjustments": [{"label": "Restructuring", "amount": "150"}, {"label": "Gain", "amount": "-50"},
                        {"label": "Owner salary", "amount": "100"}],
        "months": ["100"] * 6 + ["140"] * 6, "closing_nwc": "90"})
    assert r.status_code == 200
    body = r.json()
    assert body["ebitda"]["normalised"]["value"]["value"] == "1200"
    assert body["peg"]["value"]["value"] == "120"
    assert body["completion_adjustment"]["value"]["value"] == "-30"


def test_qoe_bad_number_is_422():
    r = client.post("/api/valuation/qoe", json={"reported_ebitda": "1,000"})
    assert r.status_code == 422
    assert "Reported EBITDA" in r.json()["detail"]

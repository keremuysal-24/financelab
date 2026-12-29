"""All figures here are illustrative, not real company data."""

from fastapi.testclient import TestClient

from financelab.api import app as api
from tests.conftest import needs_db
from tests.services.test_company_valuation_service import TICKER, seed

client = TestClient(api.app)
INPUTS = {"erp": "5", "terminal_growth": "2", "today": "2000-02-01"}  # percent strings, like the DCF form


def test_fetch_refusal_is_422(monkeypatch):
    def refuse(session, ticker, today):
        raise ValueError("NOPE not found in SEC list of US-listed tickers")
    monkeypatch.setattr(api, "fetch_company", refuse)
    monkeypatch.setitem(api.app.dependency_overrides, api.get_session, lambda: None)
    r = client.post("/api/companies/nope/fetch")
    assert r.status_code == 422 and "not found in SEC list" in r.json()["detail"]


def test_fetch_without_sec_contact_is_500(monkeypatch):
    def no_agent(session, ticker, today):
        raise RuntimeError("SEC_USER_AGENT is not set (see .env.example)")
    monkeypatch.setattr(api, "fetch_company", no_agent)
    monkeypatch.setitem(api.app.dependency_overrides, api.get_session, lambda: None)
    r = client.post("/api/companies/aapl/fetch")
    assert r.status_code == 500 and "SEC_USER_AGENT" in r.json()["detail"]


def test_bad_number_names_the_field(monkeypatch):
    monkeypatch.setitem(api.app.dependency_overrides, api.get_session, lambda: None)
    r = client.post("/api/companies/aapl/valuation", json={"erp": "abc"})
    assert r.status_code == 422 and "ERP" in r.json()["detail"]


def no_floats(node, path="$"):
    """Every number must travel as a string; the only ints allowed are counts."""
    if isinstance(node, dict):
        for k, v in node.items():
            no_floats(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            no_floats(v, f"{path}[{i}]")
    else:
        assert not isinstance(node, float), path
        assert not isinstance(node, int) or isinstance(node, bool) or path.endswith((".observations", ".missing")), path


@needs_db
def test_unfetched_ticker_is_404(session):
    api.app.dependency_overrides[api.get_session] = lambda: session
    try:
        r = client.post("/api/companies/nope/valuation", json=INPUTS)
    finally:
        api.app.dependency_overrides.clear()
    assert r.status_code == 404 and "fetch it first" in r.json()["detail"]


@needs_db
def test_valuation_json_is_all_strings(session):
    seed(session)
    api.app.dependency_overrides[api.get_session] = lambda: session
    try:
        body = client.post(f"/api/companies/{TICKER}/valuation", json=INPUTS).json()
        asked = client.post(f"/api/companies/{TICKER}/valuation", json={"today": "2000-02-01"}).json()
    finally:
        api.app.dependency_overrides.clear()
    no_floats(body)
    assert body["needs_input"] == []
    assert body["erp"] == {"value": "0.05", "display": "5.00%", "provenance": "ASSUMPTION",
                           "source": "your input", "missing_reason": None}
    assert body["cost_of_equity"]["value"].startswith("0.14")  # 4% + 2 x 5%
    assert body["dcf"]["value"]["value_per_share"]["currency"] == "USD"
    assert body["beta"]["value"]["r_squared"]["display"] == "100.00%"  # stock moves 2x market (prices rounded to 6dp)
    assert body["dcf"]["value"]["terminal_share_of_ev"]["display"].endswith("%")
    assert len(body["sensitivity"]) == 5 and len(body["sensitivity_axes"]["wacc"]) == 5
    assert asked["needs_input"] == ["erp"] and asked["sensitivity"] is None


def test_session_commits_before_response():
    """The page asks for /valuation as soon as /fetch answers, so the fetch must be committed by then."""
    for path in ("/api/companies/{ticker}/fetch", "/api/companies/{ticker}/valuation"):
        route = next(r for r in api.app.routes if getattr(r, "path", None) == path)
        dep = next(d for d in route.dependant.dependencies if d.call is api.get_session)
        assert dep.scope == "function", path


@needs_db
def test_snapshot_json(session):
    from tests.services.test_company_snapshot_service import seed_recent
    seed_recent(session)
    api.app.dependency_overrides[api.get_session] = lambda: session
    try:
        r = client.post(f"/api/companies/{TICKER}/snapshot", json=INPUTS)
    finally:
        api.app.dependency_overrides.clear()
    assert r.status_code == 200
    body = r.json()
    no_floats(body)
    assert body["upside"]["display"].endswith("%")
    assert body["ebit_margin"]["display"] == "16.53%"
    assert body["net_debt_to_ebitda"]["display"] == "1.60x"
    assert body["return_1y"]["value"]["simple"]["display"].endswith("%")
    assert body["valuation"]["ticker"] == TICKER


def test_snapshot_unknown_ticker_is_404(monkeypatch):
    def missing(session, ticker, ov, today):
        raise LookupError("no data for NOPE; fetch it first")
    monkeypatch.setattr(api, "company_snapshot", missing)
    monkeypatch.setitem(api.app.dependency_overrides, api.get_session, lambda: None)
    r = client.post("/api/companies/nope/snapshot", json={})
    assert r.status_code == 404 and "fetch it first" in r.json()["detail"]


@needs_db
def test_credit_json_and_excel(session):
    seed(session)
    api.app.dependency_overrides[api.get_session] = lambda: session
    limits = {"max_leverage": "2", "min_cover": "5"}
    try:
        r = client.post(f"/api/companies/{TICKER}/credit", json=limits)
        x = client.post(f"/api/companies/{TICKER}/credit.xlsx", json=limits)
        bad = client.post(f"/api/companies/{TICKER}/credit", json={"max_leverage": "0"})
        unknown = client.post("/api/companies/nope/credit", json={})
    finally:
        api.app.dependency_overrides.clear()
    body = r.json()
    no_floats(body)
    assert body["years"][-1]["net_debt_to_ebitda"]["display"] == "1.60x"
    assert body["years"][-1]["ebitda_cover"]["display"] == "8.33x" and body["max_leverage"]["display"] == "2.00x"
    assert body["leverage_test"]["headroom"]["display"] == "20.00%" and body["leverage_test"]["status"] == "ok"
    assert x.status_code == 200 and x.content[:2] == b"PK" and "EXA-credit-1999-12-31.xlsx" in x.headers["content-disposition"]
    assert bad.status_code == 422 and "Maximum leverage" in bad.json()["detail"]
    assert unknown.status_code == 404

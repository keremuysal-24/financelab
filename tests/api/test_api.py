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

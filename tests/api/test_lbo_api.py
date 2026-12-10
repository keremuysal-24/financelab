from fastapi.testclient import TestClient

from financelab.api.app import app

client = TestClient(app)

# Illustrative worked example (see tests/core/test_lbo.py), not company data.
BODY = {"entry_ebitda": "100", "entry_multiple": "10", "leverage": "5", "interest_rate": "10", "ebitda_growth": "10",
        "cash_conversion": "50", "tax_rate": "0", "exit_multiple": "10", "years": "2", "currency": "EUR"}


def test_lbo_hand_checkable_as_strings():
    r = client.post("/api/valuation/lbo", json=BODY)
    assert r.status_code == 200
    res = r.json()["result"]["value"]
    assert res["exit_equity"] == {"value": "726", "display": "726.00", "currency": "EUR"}
    assert res["moic"] == {"value": "1.452", "display": "1.45x"}
    assert res["irr"]["display"] == "20.50%"
    grid = r.json()["irr_grid"]
    assert grid[2][2]["display"] == "20.50%" and r.json()["exit_multiples"] == ["8", "9", "10", "11", "12"]


def test_lbo_bad_years_is_422():
    r = client.post("/api/valuation/lbo", json={**BODY, "years": "2.5"})
    assert r.status_code == 422 and "whole number" in r.json()["detail"]


def test_lbo_bad_currency_is_422():
    assert client.post("/api/valuation/lbo", json={**BODY, "currency": "euro"}).status_code == 422


def test_lbo_excel_download():
    r = client.post("/api/valuation/lbo.xlsx", json=BODY)
    assert r.status_code == 200 and r.content[:2] == b"PK"  # an xlsx is a zip file
    assert "lbo-model.xlsx" in r.headers["content-disposition"]


def test_lbo_excel_with_no_equity_is_409():
    assert client.post("/api/valuation/lbo.xlsx", json={**BODY, "leverage": "10"}).status_code == 409

from fastapi.testclient import TestClient

from financelab.api.app import app

client = TestClient(app)

# Illustrative, not a real fund: see tests/core/test_pension.py
Q = {"assets": "220", "asset_duration": "0", "payment": "100", "years": "2", "rate": "0"}


def test_funding_hand_checkable_as_strings():
    r = client.get("/api/portfolio/funding", params=Q)
    assert r.status_code == 200
    f = r.json()["value"]
    assert f["funding_ratio"] == {"value": "1.1", "display": "110.00%"}
    assert f["shocked"][4]["rate_shock"]["display"] == "+100 bp"


def test_funding_bad_years_is_422():
    r = client.get("/api/portfolio/funding", params={**Q, "years": "1.5"})
    assert r.status_code == 422 and "whole number" in r.json()["detail"]


def test_funding_workbook_downloads():
    r = client.get("/api/portfolio/funding.xlsx", params=Q)
    assert r.status_code == 200 and r.content[:2] == b"PK"  # an xlsx is a zip file


def test_funding_workbook_needs_a_rate_when_flat():
    r = client.get("/api/portfolio/funding.xlsx", params={**Q, "rate": ""})
    assert r.status_code == 422


def test_funding_curve_risk_by_hand():
    # Q: 100 in years 1 and 2 at 0%: the steepener moves the 2y key rate -50 bp: 100/0.995 + 100/0.995^2 = 201.51
    r = client.get("/api/portfolio/funding-curve-risk", params=Q)
    assert r.status_code == 200
    steep = next(t for t in r.json()["twists"]["value"] if t["scenario"] == "Steepener")
    assert steep["liabilities"]["display"] == "201.51" and steep["funding_ratio"]["display"] == "109.18%"

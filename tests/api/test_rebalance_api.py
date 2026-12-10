from fastapi.testclient import TestClient

from financelab.api.app import app

client = TestClient(app)


def test_rebalance_hand_example():
    r = client.post("/api/portfolio/rebalance", json={"holdings": "Equities, 70, 60\nBonds, 30, 40", "band": "5"})
    assert r.status_code == 200
    v = r.json()["value"]
    assert v["rebalance_needed"] is True and v["turnover"]["display"] == "10.00%"
    eq = v["positions"][0]
    assert eq["drift"]["display"] == "+10.0 pp" and eq["trade"]["value"] == "-10" and eq["weight"]["display"] == "70.00%"


def test_rebalance_rejects_bad_lines():
    r = client.post("/api/portfolio/rebalance", json={"holdings": "Equities 70 60"})
    assert r.status_code == 422 and "Line 1" in r.json()["detail"]

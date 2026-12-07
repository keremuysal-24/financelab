"""Same illustrative peer set as tests/services/test_comps_service.py, through HTTP."""

from datetime import date

from fastapi.testclient import TestClient

from financelab.api import app as api
from tests.conftest import needs_db
from tests.services.test_comps_service import seeded  # noqa: F401  (fixture)

pytestmark = needs_db
client = TestClient(api.app)


def post(session, ticker, peers):
    api.app.dependency_overrides[api.get_session] = lambda: session
    try:
        return client.post(f"/api/companies/{ticker}/comps", json={"peers": peers, "today": "2000-02-01"})
    finally:
        api.app.dependency_overrides.clear()


def test_comps_as_strings(seeded):  # noqa: F811
    body = post(seeded, "TGTX", ["PRX1", "PRX2", "PRX3"]).json()
    s = body["stats"]["ev_ebitda"]["value"]
    assert s["median"] == {"value": "12", "display": "12.00x"} and s["count"] == 3
    assert body["peers"][0]["multiples"]["pe"]["display"] == "12.00x"
    mid = body["implied_per_share"]["ev_ebitda"]["value"]["mid"]
    assert mid == {"value": "20", "display": "20.00", "currency": "USD"}
    assert body["as_of"] == date(2000, 2, 1).isoformat()


def test_unfetched_is_404(seeded):  # noqa: F811
    r = post(seeded, "TGTX", ["NOPE"])
    assert r.status_code == 404 and "NOPE" in r.json()["detail"]


def test_net_debt_override_in_millions(seeded):  # noqa: F811
    api.app.dependency_overrides[api.get_session] = lambda: seeded
    try:
        ok = client.post("/api/companies/TGTX/comps", json={"peers": ["PRX1", "PRX2", "PRX3"], "today": "2000-02-01",
                                                            "net_debt": {"PRX1": "0.00004"}})  # 40 USD, in millions
        bad = client.post("/api/companies/TGTX/comps", json={"peers": ["PRX1"], "net_debt": {"PRX1": "lots"}})
    finally:
        api.app.dependency_overrides.clear()
    assert ok.json()["peers"][0]["multiples"]["ev_ebitda"]["value"] == "10"  # same as the reported 40
    assert bad.status_code == 422 and "PRX1" in bad.json()["detail"]


def test_football_field_as_strings(seeded):  # noqa: F811
    api.app.dependency_overrides[api.get_session] = lambda: seeded
    try:
        r = client.post("/api/companies/TGTX/football-field",
                        json={"peers": ["PRX1", "PRX2", "PRX3"], "today": "2000-02-01"})
    finally:
        api.app.dependency_overrides.clear()
    bars = {b["label"]: b["band"] for b in r.json()["bars"]}
    assert bars["EV/EBITDA comps"]["value"]["mid"] == {"value": "20", "display": "20.00", "currency": "USD"}
    assert bars["DCF"]["value"] is None and bars["DCF"]["missing_reason"]

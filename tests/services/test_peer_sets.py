import json
import re

from financelab.services import peer_sets as ps
from tests.conftest import needs_db


def test_preset_file_is_identifiers_only_and_every_set_can_be_compared():
    data = json.loads(ps.PEER_SETS_FILE.read_text())
    for s in data["sets"]:
        assert len(s["members"]) >= 4, s["name"]  # a target plus at least 3 peers, the comps minimum
        for ticker, lei in s["members"]:
            assert re.fullmatch(r"[A-Z0-9.]+", ticker)
            assert lei is None or (ticker.endswith(".AS") and re.fullmatch(r"[A-Z0-9]{20}", lei))
    tickers = [t for s in data["sets"] for t, _ in s["members"]]
    assert len(tickers) == len(set(tickers))


@needs_db
def test_unstored_members_say_how_to_load_them(session):
    _, sets = ps.peer_sets(session)
    m = next(m for s in sets for m in s.members if m.ticker == "ASML.AS")
    assert m.load == "python -m financelab.ingestion.esef ASML.AS 724500Y6DUVHQD6OXN27"
    us = next(m for s in sets for m in s.members if m.ticker == "AMAT")
    assert us.lei is None and "EDGAR" in us.load

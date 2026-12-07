"""Illustrative figures only. Reuses the comps peer set: target TGTX implies 18 / 20 / 22 per share on EV/EBITDA."""

from datetime import date
from decimal import Decimal as D

from financelab.db.models import Price
from financelab.ingestion.market import REAL_SOURCE
from financelab.services.company_valuation import Overrides
from financelab.services.football_field import football_field
from tests.conftest import needs_db
from tests.services.test_comps_service import TODAY, seeded, usd  # noqa: F401  (fixture)

pytestmark = needs_db


def add_closes(session):
    # with the seeded 1.00 on 2000-01-31: the year's low is 0.80, the high 1.50
    for day, close in ((date(1999, 2, 2), "0.8"), (date(1999, 8, 2), "1.5")):
        session.add(Price(symbol="TGTX", price_date=day, close=D(close), currency="USD", provenance="SOURCED",
                          source=REAL_SOURCE))
    session.flush()


def test_football_field_bars(seeded):  # noqa: F811
    add_closes(seeded)
    f = football_field(seeded, "TGTX", Overrides(), ["PRX1", "PRX2", "PRX3"], {}, TODAY)
    bars = {b.label: b.band for b in f.bars}
    assert list(bars) == ["DCF", "EV/EBITDA comps", "EV/EBIT comps", "P/E comps", "52-week trading range"]
    ev = bars["EV/EBITDA comps"].value
    assert (ev.low, ev.mid, ev.high) == (usd(18), usd(20), usd(22))
    week = bars["52-week trading range"].value
    assert (week.low, week.mid, week.high) == (usd("0.8"), None, usd("1.5"))
    assert f.price.value == usd(1)


def test_missing_bars_keep_their_reason(seeded):  # noqa: F811
    f = football_field(seeded, "TGTX", Overrides(), [], {}, TODAY)
    bars = {b.label: b.band for b in f.bars}
    assert list(bars) == ["DCF", "52-week trading range"]  # no peers, no comps bars
    assert bars["DCF"].value is None and "needs input" in bars["DCF"].missing_reason  # no ERP or beta seeded
    assert "a full year" in bars["52-week trading range"].missing_reason  # one close only

from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace as NS

from financelab.core.values import Provenance, Tagged
from financelab.services import macro_memo as memo


def _s(v):
    return Tagged(D(v), Provenance.SOURCED, "Source: test")


def _c(v):
    return Tagged(D(v), Provenance.CALCULATED, "formula")


def test_memo_messages_from_illustrative_figures(monkeypatch):
    # illustrative: NL HICP 3.0% vs euro area 2.5% (+0.5 pp); deposit 2.0%, real -0.4%; rule 2.6% -> 0.6 pp looser;
    # NL 10y 3.0% vs euro area 3.5% (0.5 pp below), breakeven 2.0%, real 1.0%
    hicp = NS(indicator="Inflation (HICP, y/y)", period=date(2999, 1, 1), nl=_s("0.03"), euro_area=_s("0.025"), gap=_c("0.005"))
    monkeypatch.setattr(memo, "nl_vs_euro_area", lambda s: [hicp])
    monkeypatch.setattr(memo, "dutch_inflation", lambda s, months: (_ for _ in ()).throw(LookupError("no CPI loaded")))
    monkeypatch.setattr(memo, "euro_real_policy_rate", lambda s, t: NS(policy_rate=_s("0.02"), real_rate=_c("-0.004")))
    monkeypatch.setattr(memo, "taylor_vs_ecb", lambda *a, **k: NS(month=date(2999, 1, 1), rule_rate=_c("0.026"),
                                                                  actual_minus_rule=_c("-0.006")))
    monkeypatch.setattr(memo, "real_long_rates", lambda s, t, d: NS(
        month=date(2999, 1, 1), nl_nominal=_s("0.03"), euro_area_nominal=_s("0.035"), expected_inflation=_c("0.02"),
        nl_real=_c("0.01")))
    monkeypatch.setattr(memo, "euro_yield_curve", lambda s, t: (_ for _ in ()).throw(LookupError("no curve loaded")))
    monkeypatch.setattr(memo, "debt_dynamics", lambda s, g: (_ for _ in ()).throw(LookupError("no fiscal data loaded")))

    m = memo.macro_memo(None, date(2999, 2, 1))
    assert m.messages[0] == ("Dutch inflation was 3.0% in January 2999 (HICP), 0.5 pp above the euro area's 2.5% "
                             "and above the ECB's 2% target.")
    assert m.messages[1] == ("The ECB deposit rate of 2.0% is negative in real terms (-0.4%), 0.6 pp looser than a "
                             "simple Taylor rule on core inflation.")
    assert m.messages[2] == ("The Dutch 10-year yield is 3.0%, 1.0% after the market's 2.0% breakeven inflation, and "
                             "0.5 pp below the euro area average.")
    missing = {l.label: l.figure.missing_reason for l in m.lines if l.figure.value is None}
    assert missing["Euro AAA curve slope, 10y minus 2y"] == "no curve loaded"  # said to be missing, never filled
    assert "Government debt, Netherlands (% of GDP)" in missing and "Source: test" in m.sources

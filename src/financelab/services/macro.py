"""Macro: Dutch inflation from CBS, the ECB's real policy rate and yield curve, NL vs euro area. No formulas here."""

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from financelab.services.parsing import number

from financelab.core.macro import (
    ForecastErrors, PeriodInflation, breakeven_inflation, interpolate_yield, debt_path, debt_stabilising_balance, debt_year, forecast_errors, gap, theil_u, period_inflation, taylor_rule, term_spread,
    year_on_year,
)
from financelab.core.returns import real_return, years_before
from financelab.core.valuation import annual_from_continuous
from financelab.core.values import Provenance, Tagged
from financelab.db.models import MacroObservation, Rate
from financelab.ingestion.cbs import CPI_SERIES, CPI_UNIT, INFLATION_SERIES, SOURCE
from financelab.ingestion.cpb import LABELS as CPB_LABELS, VARIABLES as CPB_VARIABLES, forecast_series, outcome_series
from financelab.ingestion.ecb import (
    DFR_SERIES, DFR_SOURCE, SPF_SERIES, SPF_SOURCE, curve_series, curve_source, long_rate_series, long_rate_source,
)
from financelab.ingestion.bundesbank import (
    CURVE_YEARS, LINKER_MATURITY, LINKER_SERIES, LINKER_SOURCE, curve_series as bund_series, curve_source as bund_source,
)
from financelab.ingestion.eurostat import (
    CORE_HICP,
    FISCAL, FISCAL_GEOS, FISCAL_UNIT, GEOS, INDICATORS, Indicator, fiscal_series, fiscal_source, series, source,
)
from financelab.providers.ecb import CURVE_MATURITIES

# CBS publishes inflation to 0.1 point, worked out from the unrounded index; ours uses the 2-decimal index.
TOLERANCE = Decimal("0.001")


@dataclass(frozen=True)
class InflationMonth:
    month: date
    cpi: Tagged[Decimal]  # SOURCED index level
    published: Tagged[Decimal]  # SOURCED: CBS's inflation, as a fraction
    ours: Tagged[Decimal]  # CALCULATED from the index
    agrees: bool | None  # None when either side is missing


@dataclass(frozen=True)
class Inflation:
    source: str
    unit: str
    loaded_at: datetime
    months: list[InflationMonth]  # newest first


def _series(session: Session, series: str) -> dict[date, Decimal]:
    rows = session.execute(select(MacroObservation.period, MacroObservation.value)
                           .where(MacroObservation.series == series, MacroObservation.source == SOURCE))
    return dict(rows.all())


def dutch_inflation(session: Session, months: int = 13) -> Inflation:
    """The latest `months` months. Raises LookupError if nothing has been loaded yet."""
    index, published = _series(session, CPI_SERIES), _series(session, INFLATION_SERIES)
    if not published:
        raise LookupError("no Dutch CPI loaded yet: run python -m financelab.ingestion.cbs")
    loaded_at = session.scalar(select(func.max(MacroObservation.loaded_at)).where(MacroObservation.source == SOURCE))
    out = []
    for m in sorted(published, reverse=True)[:months]:
        ours = year_on_year(index, m)
        cpi = (Tagged(index[m], Provenance.SOURCED, SOURCE) if m in index else
               Tagged(None, Provenance.SOURCED, SOURCE, missing_reason="CBS has not published the index yet"))
        agrees = None if ours.value is None else abs(ours.value - published[m]) <= TOLERANCE
        out.append(InflationMonth(m, cpi, Tagged(published[m], Provenance.SOURCED, SOURCE), ours, agrees))
    return Inflation(SOURCE, CPI_UNIT, loaded_at, out)


def _month(label: str, text: str) -> date:
    try:
        return date.fromisoformat(text.strip() + "-01")
    except ValueError:
        raise ValueError(f"{label}: {text!r} is not a month (use YYYY-MM)") from None


def dutch_period_inflation(session: Session, start_text: str, end_text: str) -> tuple[str, Tagged[PeriodInflation]]:
    """Dutch CPI inflation between two months typed as YYYY-MM, with its source.

    Raises ValueError on a bad month and LookupError if no CPI has been loaded yet.
    """
    start, end = _month("From", start_text), _month("To", end_text)
    index = _series(session, CPI_SERIES)  # one series, one base year (CPI_UNIT)
    if not index:
        raise LookupError("no Dutch CPI loaded yet: run python -m financelab.ingestion.cbs")
    return SOURCE, period_inflation(index, start, end)


@dataclass(frozen=True)
class RealPolicyRate:
    as_of: date
    policy_rate: Tagged[Decimal]  # SOURCED: ECB deposit facility rate in force on as_of
    expected_inflation: Tagged[Decimal]  # SOURCED: SPF forecast for the year after the latest round
    real_rate: Tagged[Decimal]  # CALCULATED: Fisher


def _missing(reason: str) -> Tagged:
    return Tagged(None, Provenance.SOURCED, missing_reason=f"{reason}: run python -m financelab.ingestion.ecb")


def _policy_rate_on(session: Session, day: date) -> Tagged[Decimal]:
    """The ECB deposit facility rate in force on `day` (SOURCED), or missing with a reason."""
    dfr = session.scalars(select(Rate).where(Rate.series == DFR_SERIES, Rate.rate_date <= day)
                          .order_by(Rate.rate_date.desc())).first()
    return _missing("no ECB deposit rate stored") if dfr is None else Tagged(
        dfr.value, Provenance.SOURCED, source=f"{DFR_SOURCE}; in force since {dfr.rate_date}")


def euro_real_policy_rate(session: Session, today: date) -> RealPolicyRate:
    """The ECB deposit rate deflated by expected inflation, both as known on `today`."""
    policy = _policy_rate_on(session, today)

    survey = session.scalar(select(func.max(MacroObservation.period))
                            .where(MacroObservation.series.like(SPF_SERIES + "%"), MacroObservation.period <= today))
    row = None if survey is None else session.scalars(select(MacroObservation).where(
        MacroObservation.series == f"{SPF_SERIES}{survey.year + 1}", MacroObservation.period == survey)).first()
    if row is None:
        expected = _missing("no SPF forecast for next year stored")
    else:
        expected = Tagged(row.value, Provenance.SOURCED, source=(
            f"{SPF_SOURCE}, {survey.year} Q{(survey.month + 2) // 3} round, for {survey.year + 1}"))

    if policy.value is None or expected.value is None:
        real = Tagged(None, Provenance.CALCULATED, missing_reason="needs the deposit rate and expected inflation")
    else:
        real = replace(real_return(policy.value, expected.value),
                       source="Fisher: (1 + deposit rate) / (1 + expected inflation) - 1")
    return RealPolicyRate(today, policy, expected, real)


@dataclass(frozen=True)
class RealLongPoint:
    month: date
    expected_inflation: Decimal  # survey: latest SPF round on or before the month; market: breakeven at the month's end
    nl_real: Decimal | None  # real 10y yield, CALCULATED; None if the nominal yield is missing that month
    euro_area_real: Decimal | None


@dataclass(frozen=True)
class Breakeven:
    day: date
    maturity: Decimal  # years left on the linker
    nominal: Tagged[Decimal]  # CALCULATED: Bund curve interpolated at that maturity
    real: Tagged[Decimal]  # SOURCED: the linker's yield
    breakeven: Tagged[Decimal]  # CALCULATED, Fisher


@dataclass(frozen=True)
class RealLongRates:
    month: date  # latest month with both yields and an expected-inflation figure
    deflator: str  # "survey" or "market"
    nl_nominal: Tagged[Decimal]  # SOURCED
    euro_area_nominal: Tagged[Decimal]  # SOURCED
    expected_inflation: Tagged[Decimal]  # survey: SOURCED proxy; market: CALCULATED breakeven (see Guide 7.6c)
    nl_real: Tagged[Decimal]  # CALCULATED, Fisher
    euro_area_real: Tagged[Decimal]  # CALCULATED, Fisher
    breakeven: Breakeven | None  # the inputs behind the market figure; None for the survey
    history: list[RealLongPoint]  # oldest first, from the first month with an expected-inflation figure


def breakeven_history(session: Session, today: date) -> list[Breakeven]:
    """Daily breakeven inflation from the inflation-linked Bund and the Bund curve, oldest first (Guide 7.6c)."""
    real = dict(session.execute(select(Rate.rate_date, Rate.value).where(
        Rate.series == LINKER_SERIES, Rate.rate_date <= today)).all())
    curve: dict[int, dict[date, Decimal]] = {y: dict(session.execute(select(Rate.rate_date, Rate.value).where(
        Rate.series == bund_series(y), Rate.rate_date <= today)).all()) for y in CURVE_YEARS}
    out = []
    for d in sorted(real):
        t = Decimal((LINKER_MATURITY - d).days) / Decimal("365.25")
        lo, hi = int(t), int(t) + 1
        if lo not in curve or hi not in curve or d not in curve[lo] or d not in curve[hi]:
            continue  # no curve point either side that day: skip, never guess
        nominal = interpolate_yield(t, (Decimal(lo), curve[lo][d]), (Decimal(hi), curve[hi][d]))
        out.append(Breakeven(
            d, t.quantize(Decimal("0.01")), Tagged(nominal, Provenance.CALCULATED, f"Bund curve interpolated at {t:.2f} years ({bund_source(lo)})"),
            Tagged(real[d], Provenance.SOURCED, LINKER_SOURCE),
            replace(breakeven_inflation(nominal, real[d]), source="Fisher: (1 + nominal) / (1 + real) - 1")))
    return out


def real_long_rates(session: Session, today: date, deflator: str = "survey") -> RealLongRates:
    """Nominal 10y yields for NL and the euro area deflated by expected inflation: the SPF longer-term survey (a proxy)
    or the market's breakeven from inflation-linked Bunds. Raises ValueError on a bad deflator, LookupError if data
    is missing."""
    if deflator not in ("survey", "market"):
        raise ValueError("Expected inflation: survey or market")
    nominal = {g: dict(session.execute(select(Rate.rate_date, Rate.value).where(
        Rate.series == long_rate_series(g), Rate.rate_date <= today)).all()) for g in ("NL", "U2")}
    if not nominal["NL"] or not nominal["U2"]:
        raise LookupError("no 10-year yields loaded yet: run python -m financelab.ingestion.ecb")

    if deflator == "survey":
        surveys = sorted(session.execute(select(MacroObservation.period, MacroObservation.value).where(
            MacroObservation.series == SPF_SERIES + "LT", MacroObservation.period <= today)).all())
        if not surveys:
            raise LookupError("no SPF longer-term expectation loaded yet: run python -m financelab.ingestion.ecb")

        def expected(m: date) -> Decimal | None:
            known = [v for p, v in surveys if p <= m]
            return known[-1] if known else None
    else:
        days = breakeven_history(session, today)
        if not days:
            raise LookupError("no breakeven inputs loaded yet: run python -m financelab.ingestion.bundesbank")
        month_end = {date(b.day.year, b.day.month, 1): b for b in days}  # later days overwrite: the month's last one

        def expected(m: date) -> Decimal | None:
            return month_end[m].breakeven.value if m in month_end else None

    def real(n: Decimal | None, e: Decimal) -> Decimal | None:
        return None if n is None else real_return(n, e).value

    history = [RealLongPoint(m, e, real(nominal["NL"].get(m), e), real(nominal["U2"].get(m), e))
               for m in sorted(set(nominal["NL"]) | set(nominal["U2"])) if (e := expected(m)) is not None]
    both = [p for p in history if p.nl_real is not None and p.euro_area_real is not None]
    if not both:
        raise LookupError("no month has both 10-year yields and an expected-inflation figure")
    m = both[-1].month
    pi = expected(m)
    if deflator == "survey":
        survey = max(p for p, _ in surveys if p <= m)
        expected_tag = Tagged(pi, Provenance.SOURCED, f"{SPF_SOURCE}, longer term, {survey.year} "
                                                      f"Q{(survey.month + 2) // 3} round; euro area proxy for Dutch 10y expectations")
        detail = None
    else:
        detail = month_end[m]
        expected_tag = replace(detail.breakeven, source=(f"breakeven from inflation-linked Bund 2033 on {detail.day}, "
                                                         f"{detail.maturity:.1f} years left; inflation compensation, not pure expectations"))
    fisher = "Fisher: (1 + nominal 10y) / (1 + expected inflation) - 1"
    return RealLongRates(
        m, deflator, Tagged(nominal["NL"][m], Provenance.SOURCED, f"{long_rate_source('NL')}, {m:%b %Y}"),
        Tagged(nominal["U2"][m], Provenance.SOURCED, f"{long_rate_source('U2')}, {m:%b %Y}"), expected_tag,
        replace(real_return(nominal["NL"][m], pi), source=fisher), replace(real_return(nominal["U2"][m], pi), source=fisher),
        detail, history)


@dataclass(frozen=True)
class CurvePoint:
    maturity: str  # "3M" ... "30Y"
    years: Decimal  # where it sits on the maturity axis: 3M = 0.25
    spot: Tagged[Decimal]  # annually compounded, CALCULATED from the ECB's continuously compounded rate


@dataclass(frozen=True)
class YieldCurve:
    curve_date: date
    points: list[CurvePoint]  # shortest maturity first
    slope_10y_2y: Tagged[Decimal]  # term spread; negative = inverted


@dataclass(frozen=True)
class EuroCurves:
    latest: YieldCurve
    year_earlier: YieldCurve | None  # None when the stored history doesn't reach back a year


def _years(maturity: str) -> Decimal:
    n = Decimal(maturity[:-1])
    return n / 12 if maturity.endswith("M") else n


def _curve_on(session: Session, on_or_before: date) -> YieldCurve | None:
    """The curve on the latest ECB business day on or before the date; None if nothing is stored by then."""
    day = session.scalar(select(func.max(Rate.rate_date)).where(Rate.series == curve_series("10Y"),
                                                                Rate.rate_date <= on_or_before))
    if day is None:
        return None
    stored = dict(session.execute(select(Rate.series, Rate.value).where(
        Rate.series.in_([curve_series(m) for m in CURVE_MATURITIES]), Rate.rate_date == day)).all())
    points = []
    for m in CURVE_MATURITIES:
        cc = stored.get(curve_series(m))
        spot = Tagged(None, Provenance.CALCULATED, missing_reason=f"no {m} yield stored for {day}") if cc is None else (
            replace(annual_from_continuous(cc), source=f"{curve_source(m)}; as annual: e^r - 1"))
        points.append(CurvePoint(m, _years(m), spot))
    by = {p.maturity: p.spot.value for p in points}
    slope = (Tagged(None, Provenance.CALCULATED, missing_reason="needs the 10Y and 2Y yields")
             if by["10Y"] is None or by["2Y"] is None else term_spread(by["10Y"], by["2Y"]))
    return YieldCurve(day, points, slope)


CURVE_SOURCE = ("ECB euro area AAA government bond spot curve (Svensson), converted to annual rates; "
                "linear between maturities, flat beyond 30 years")


def curve_points(session: Session, today: date) -> tuple[date, dict[Decimal, Decimal]]:
    """The stored curve on or before `today` as maturity in years -> annual spot rate. Raises LookupError if none."""
    curve = _curve_on(session, today)
    if curve is None:
        raise LookupError("no ECB yield curve loaded yet: run python -m financelab.ingestion.ecb")
    return curve.curve_date, {p.years: p.spot.value for p in curve.points if p.spot.value is not None}


@dataclass(frozen=True)
class SpreadMonth:
    day: date  # the month's last ECB business day with both yields stored
    slope_10y_2y: Tagged[Decimal]


def term_spread_history(session: Session, start: date = date.min) -> list[SpreadMonth]:
    """The 10y - 2y euro AAA spread at each month's end, both yields as annual rates. Raises LookupError if none."""
    rows = session.execute(select(Rate.rate_date, Rate.series, Rate.value).where(
        Rate.series.in_([curve_series("2Y"), curve_series("10Y")]), Rate.rate_date >= start)).all()
    by_day: dict[date, dict[str, Decimal]] = {}
    for day, series, value in rows:
        by_day.setdefault(day, {})[series] = value
    month_end: dict[tuple[int, int], date] = {}
    for day in sorted(d for d, v in by_day.items() if len(v) == 2):
        month_end[(day.year, day.month)] = day  # later days overwrite earlier ones
    if not month_end:
        raise LookupError("no ECB yield curve loaded yet: run python -m financelab.ingestion.ecb")
    out = []
    for day in month_end.values():
        v = by_day[day]
        ten, two = (annual_from_continuous(v[curve_series(m)]).value for m in ("10Y", "2Y"))
        out.append(SpreadMonth(day, replace(term_spread(ten, two), source="y(10Y) - y(2Y), annual rates")))
    return out


def euro_yield_curve(session: Session, today: date) -> EuroCurves:
    """The euro AAA curve as known on `today`, and the curve a year before that day. Raises LookupError if none."""
    latest = _curve_on(session, today)
    if latest is None:
        raise LookupError("no ECB yield curve loaded yet: run python -m financelab.ingestion.ecb")
    return EuroCurves(latest, _curve_on(session, years_before(latest.curve_date, 1)))


@dataclass(frozen=True)
class ComparisonPoint:
    period: date
    nl: Decimal
    euro_area: Decimal


@dataclass(frozen=True)
class Comparison:
    indicator: str
    frequency: str  # "monthly" or "quarterly"
    source: str
    period: date | None  # the latest period both sides have published
    nl: Tagged[Decimal]  # SOURCED
    euro_area: Tagged[Decimal]  # SOURCED, EA21
    gap: Tagged[Decimal]  # CALCULATED: nl - euro_area
    history: list[ComparisonPoint]  # common periods only, oldest first


def _compare(session: Session, ind: Indicator, points: int) -> Comparison:
    src = source(ind)
    home, area = ({p: v for p, v in session.execute(select(MacroObservation.period, MacroObservation.value).where(
        MacroObservation.series == series(geo, ind), MacroObservation.source == src))} for geo in GEOS)
    common = sorted(home.keys() & area.keys())  # never compare different months
    frequency = "quarterly" if ind.start[5] == "Q" else "monthly"
    if not common:
        why = f"no period with both NL and euro area {ind.label} stored: run python -m financelab.ingestion.eurostat"
        none = Tagged(None, Provenance.SOURCED, src, missing_reason=why)
        return Comparison(ind.label, frequency, src, None, none, none,
                          Tagged(None, Provenance.CALCULATED, missing_reason=why), [])
    t = common[-1]
    return Comparison(ind.label, frequency, src, t, Tagged(home[t], Provenance.SOURCED, src),
                      Tagged(area[t], Provenance.SOURCED, f"{src}, euro area EA21"),
                      replace(gap(home[t], area[t]), source="NL - euro area, same period"),
                      [ComparisonPoint(p, home[p], area[p]) for p in common[-points:]])


def nl_vs_euro_area(session: Session) -> list[Comparison]:
    """Inflation, unemployment and GDP growth for NL and the euro area: 3 years of months, 12 quarters."""
    out = [_compare(session, ind, 12 if ind.start[5] == "Q" else 36) for ind in INDICATORS]
    if all(c.period is None for c in out):
        raise LookupError("no Eurostat data loaded yet: run python -m financelab.ingestion.eurostat")
    return out


ECB_TARGET = Decimal("0.02")
ECB_TARGET_SOURCE = "ECB monetary policy strategy (July 2021): symmetric 2% inflation target over the medium term"
SENSITIVITY_NEUTRAL = tuple(Decimal(x) for x in ("0", "0.005", "0.01", "0.015"))  # r*, rows
SENSITIVITY_GAP = tuple(Decimal(x) for x in ("-0.02", "-0.01", "0", "0.01", "0.02"))  # output gap, columns
HISTORY_START = date(2015, 1, 1)


@dataclass(frozen=True)
class SensitivityCell:
    output_gap: Decimal
    rule: Decimal  # CALCULATED


@dataclass(frozen=True)
class SensitivityRow:
    neutral_rate: Decimal
    cells: list[SensitivityCell]


@dataclass(frozen=True)
class TaylorPoint:
    month: date
    rule: Decimal  # CALCULATED with that month's inflation and today's r* (low end) and output gap
    rule_high: Decimal  # the same at the high end of your r* range
    actual: Decimal | None  # deposit rate in force at the month's end; None before the first stored decision


@dataclass(frozen=True)
class TaylorVsEcb:
    month: date  # the inflation month used
    measure: str  # "headline" or "core"
    inflation: Tagged[Decimal]  # SOURCED, euro area HICP (headline or core)
    inflation_target: Tagged[Decimal]  # SOURCED, ECB strategy
    neutral_rate: Tagged[Decimal]  # ASSUMPTION, low end of the r* range
    neutral_rate_high: Tagged[Decimal]  # ASSUMPTION, high end (equal to neutral_rate when no range is given)
    output_gap: Tagged[Decimal]  # ASSUMPTION
    rule_rate: Tagged[Decimal]  # CALCULATED at the low r*
    rule_rate_high: Tagged[Decimal]  # CALCULATED at the high r*
    actual_rate: Tagged[Decimal]  # SOURCED, deposit rate in force on `today`
    actual_minus_rule: Tagged[Decimal]  # CALCULATED; negative = looser than the rule
    sensitivity: list[SensitivityRow]
    history: list[TaylorPoint]  # oldest first


def _month_end(m: date) -> date:
    return date(m.year + m.month // 12, m.month % 12 + 1, 1) - timedelta(days=1)


def taylor_vs_ecb(session: Session, today: date, neutral_text: str, gap_text: str, measure: str = "headline",
                  neutral_high_text: str = "") -> TaylorVsEcb:
    """The Taylor rule on the latest euro area inflation vs the ECB deposit rate. r* (optionally a low-high range) and
    the output gap are typed in percent ("0.5" = 0.5%); measure is "headline" or "core" HICP.
    Raises ValueError on a bad input and LookupError if no inflation is stored."""
    neutral, out_gap = number("Neutral real rate", neutral_text) / 100, number("Output gap", gap_text) / 100
    high = number("Neutral real rate, high end", neutral_high_text) / 100 if neutral_high_text.strip() else neutral
    if high < neutral:
        raise ValueError("Neutral real rate, high end: must be at least the low end")
    indicator = {"headline": INDICATORS[0], "core": CORE_HICP}.get(measure)
    if indicator is None:
        raise ValueError("Inflation measure: headline or core")
    hicp = series("EA21", indicator)
    src = f"{source(indicator)}, euro area EA21, {measure}"
    inflation = dict(session.execute(select(MacroObservation.period, MacroObservation.value).where(
        MacroObservation.series == hicp, MacroObservation.source == source(indicator),
        MacroObservation.period <= today)).all())
    if not inflation:
        raise LookupError(f"no euro area {measure} inflation loaded yet: run python -m financelab.ingestion.eurostat")
    month = max(inflation)
    pi = inflation[month]

    rule = replace(taylor_rule(neutral, pi, ECB_TARGET, out_gap), source="r* + pi + 0.5(pi - pi*) + 0.5 y")
    rule_high = replace(taylor_rule(high, pi, ECB_TARGET, out_gap), source="the same at the high r*")
    actual = _policy_rate_on(session, today)
    diff = (Tagged(None, Provenance.CALCULATED, missing_reason="needs the deposit rate") if actual.value is None
            else replace(gap(actual.value, rule.value), source="deposit rate - Taylor rule"))

    sensitivity = [SensitivityRow(r, [SensitivityCell(y, taylor_rule(r, pi, ECB_TARGET, y).value) for y in SENSITIVITY_GAP])
                   for r in SENSITIVITY_NEUTRAL]

    decisions = session.execute(select(Rate.rate_date, Rate.value).where(Rate.series == DFR_SERIES)
                                .order_by(Rate.rate_date)).all()
    history = []
    for m in sorted(p for p in inflation if p >= HISTORY_START):
        end = _month_end(m)
        in_force = [v for d, v in decisions if d <= end]
        history.append(TaylorPoint(m, taylor_rule(neutral, inflation[m], ECB_TARGET, out_gap).value,
                                   taylor_rule(high, inflation[m], ECB_TARGET, out_gap).value, in_force[-1] if in_force else None))

    return TaylorVsEcb(month, measure, Tagged(pi, Provenance.SOURCED, f"{src}, {month:%b %Y}"),
                       Tagged(ECB_TARGET, Provenance.SOURCED, ECB_TARGET_SOURCE),
                       Tagged(neutral, Provenance.ASSUMPTION, "your input"), Tagged(high, Provenance.ASSUMPTION, "your input"),
                       Tagged(out_gap, Provenance.ASSUMPTION, "your input"), rule, rule_high, actual, diff, sensitivity, history)


GEO_NAMES = {"NL": "Netherlands", "EA21": "Euro area (EA21)", "DE": "Germany", "FR": "France", "IT": "Italy", "ES": "Spain"}
PROJECTION_YEARS = 10


@dataclass(frozen=True)
class DebtHistoryYear:
    year: int
    debt_ratio: Decimal  # all CALCULATED from SOURCED EUR amounts
    interest_rate: Decimal
    growth: Decimal
    r_minus_g: Decimal
    primary_balance: Decimal
    change: Decimal  # = snowball - primary_balance + stock_flow
    snowball: Decimal
    stock_flow: Decimal


@dataclass(frozen=True)
class DebtPathYear:
    year: int
    debt_ratio: Decimal  # CALCULATED from the assumptions


@dataclass(frozen=True)
class DebtDynamics:
    geo: str
    name: str
    latest_year: int
    debt_ratio: Tagged[Decimal]  # CALCULATED: debt / GDP in the latest year
    interest_rate: Tagged[Decimal]  # ASSUMPTION for the projection
    growth: Tagged[Decimal]  # ASSUMPTION
    primary_balance: Tagged[Decimal]  # ASSUMPTION
    stabilising_balance: Tagged[Decimal]  # CALCULATED: pb* with the assumed r and g
    path: list[DebtPathYear]
    history: list[DebtHistoryYear]  # oldest first
    sources: str


def _assumption(label: str, text: str, last: Decimal, year: int) -> Tagged[Decimal]:
    """Typed in percent; blank means last year's observed value (still an assumption about the future)."""
    if text.strip():
        return Tagged(number(label, text) / 100, Provenance.ASSUMPTION, "your input")
    return Tagged(last, Provenance.ASSUMPTION, f"default: the {year} value, held constant")


def debt_dynamics(session: Session, geo: str, r_text: str = "", g_text: str = "", pb_text: str = "") -> DebtDynamics:
    """History of the debt ratio split into snowball, primary balance and stock-flow, and a projection.

    Raises ValueError on an unknown country or a bad input, LookupError if the data is not loaded.
    """
    if geo not in FISCAL_GEOS:
        raise ValueError(f"Country: {geo!r} is not one of {', '.join(FISCAL_GEOS)}")
    items = {i: dict(session.execute(select(MacroObservation.period, MacroObservation.value).where(
        MacroObservation.series == fiscal_series(geo, i), MacroObservation.source == fiscal_source(ds),
        MacroObservation.unit == FISCAL_UNIT)).all()) for ds, _, its in FISCAL for i in its}
    years = sorted(p.year for p in items["GD"]
                   if all(p in items[i] for i in items) and all(p.replace(year=p.year - 1) in items[i] for i in ("GD", "B1GQ")))
    history = []
    for y in years:
        t, prev = date(y, 1, 1), date(y - 1, 1, 1)
        row = debt_year(items["GD"][prev], items["GD"][t], items["D41PAY"][t], items["B9"][t],
                        items["B1GQ"][prev], items["B1GQ"][t]).value
        if row is not None:
            history.append(DebtHistoryYear(y, row.debt_ratio, row.r, row.g, gap(row.r, row.g).value, row.primary_balance,
                                           row.change, row.snowball, row.stock_flow))
    if not history:
        raise LookupError(f"no government debt data for {geo} loaded yet: run python -m financelab.ingestion.eurostat")

    last = history[-1]
    r = _assumption("Interest rate r", r_text, last.interest_rate, last.year)
    g = _assumption("Nominal growth g", g_text, last.growth, last.year)
    pb = _assumption("Primary balance pb", pb_text, last.primary_balance, last.year)
    if g.value <= -1:
        raise ValueError("Nominal growth g: must be above -100%")
    path = debt_path(last.debt_ratio, r.value, g.value, pb.value, PROJECTION_YEARS)
    return DebtDynamics(
        geo, GEO_NAMES[geo], last.year,
        Tagged(last.debt_ratio, Provenance.CALCULATED, f"gross debt / nominal GDP, {last.year}"), r, g, pb,
        replace(debt_stabilising_balance(last.debt_ratio, r.value, g.value), source="(r - g) / (1 + g) x d"),
        [DebtPathYear(last.year + i + 1, d) for i, d in enumerate(path)], history,
        "; ".join(fiscal_source(ds) for ds, _, _ in FISCAL))


@dataclass(frozen=True)
class ForecastRow:
    year: int
    forecast: Tagged[Decimal]  # ESTIMATED, source = the CPB round
    outcome_first: Tagged[Decimal]  # SOURCED: as first published (real-time)
    outcome_latest: Tagged[Decimal]  # SOURCED: today's figure
    error_first: Tagged[Decimal]  # CALCULATED: outcome - forecast
    error_latest: Tagged[Decimal]
    naive: Tagged[Decimal]  # benchmark: last full year's outcome as first published, known at the round
    naive_error: Tagged[Decimal]  # first-published outcome - naive


@dataclass(frozen=True)
class ForecastTrack:
    variable: str
    horizon: int  # 0 = current year, 1 = next year
    rows: list[ForecastRow]  # oldest first
    stats_first: Tagged[ForecastErrors]
    stats_latest: Tagged[ForecastErrors]
    naive_stats: Tagged[ForecastErrors]  # naive forecast on the same years as CPB, first-published outcomes
    theil_u: Tagged[Decimal]  # RMSE(CPB) / RMSE(naive) on those years; < 1 = CPB beats "no change"


def _tagged_series(session: Session, series: str) -> dict[int, Tagged[Decimal]]:
    rows = session.execute(select(MacroObservation.period, MacroObservation.value, MacroObservation.provenance,
                                  MacroObservation.source).where(MacroObservation.series == series)).all()
    return {p.year: Tagged(v, Provenance(prov), src) for p, v, prov, src in rows}


def _error(forecast: Tagged[Decimal], outcome: Tagged[Decimal]) -> Tagged[Decimal]:
    if forecast.value is None or outcome.value is None:
        return Tagged(None, Provenance.CALCULATED, missing_reason="needs both a forecast and an outcome")
    return replace(gap(outcome.value, forecast.value), source="outcome - forecast")


def cpb_forecast_accuracy(session: Session) -> list[ForecastTrack]:
    """CPB September forecasts vs outcomes, per variable and horizon, against first-published and latest figures.

    Raises LookupError if nothing is loaded.
    """
    tracks = []
    for var in CPB_VARIABLES:
        first, latest = _tagged_series(session, outcome_series(var, "first")), _tagged_series(session, outcome_series(var))
        for h in (0, 1):
            forecasts = _tagged_series(session, forecast_series(var, h))
            if not forecasts:
                continue
            rows = []
            for y in range(min(forecasts), max(forecasts) + 1):
                f = forecasts.get(y, Tagged(None, Provenance.ESTIMATED,
                                            missing_reason="no CPB September round with an Excel table for this year"))
                not_yet = Tagged(None, Provenance.SOURCED, "CBS via CPB", missing_reason="not realised yet")
                o1, o2 = first.get(y, not_yet), latest.get(y, not_yet)
                known = first.get(y - h - 1)  # the round is in Sep of year y - h; year y - h - 1 is the last one known
                naive = (Tagged(None, Provenance.ESTIMATED, missing_reason=f"no first-published figure for {y - h - 1}")
                         if known is None or f.value is None else
                         Tagged(known.value, Provenance.ESTIMATED, f"naive: {y - h - 1} outcome ({known.source})"))
                rows.append(ForecastRow(y, f, o1, o2, _error(f, o1), _error(f, o2), naive, _error(naive, o1)))
            pairs = lambda pick: [(r.forecast.value, pick(r).value) for r in rows
                                  if r.forecast.value is not None and pick(r).value is not None]
            both = [r for r in rows if None not in (r.forecast.value, r.naive.value, r.outcome_first.value)]
            cpb_same = forecast_errors([(r.forecast.value, r.outcome_first.value) for r in both])
            naive_stats = forecast_errors([(r.naive.value, r.outcome_first.value) for r in both])
            u = (theil_u(cpb_same.value.rmse, naive_stats.value.rmse) if naive_stats.value
                 else Tagged(None, Provenance.CALCULATED, missing_reason=naive_stats.missing_reason))
            tracks.append(ForecastTrack(CPB_LABELS[var], h, rows, forecast_errors(pairs(lambda r: r.outcome_first)),
                                        forecast_errors(pairs(lambda r: r.outcome_latest)), naive_stats, u))
    if not tracks:
        raise LookupError("no CPB forecasts loaded yet: run python -m financelab.ingestion.cpb")
    return tracks

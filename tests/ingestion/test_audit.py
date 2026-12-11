from datetime import date
from decimal import Decimal

from sqlalchemy import select

from financelab.db.models import ImportRun, Rate
from financelab.ingestion.audit import attempt
from tests.conftest import needs_db

pytestmark = needs_db

DATASET = "illustrative test dataset"


def _runs(session):
    return session.scalars(select(ImportRun).where(ImportRun.dataset == DATASET)).all()


def test_a_successful_load_is_recorded_with_its_row_count(session):
    assert attempt(session, DATASET, lambda: 3) == "ok"
    (run,) = _runs(session)
    assert (run.status, run.rows, run.added, run.error) == ("ok", 3, None, None)
    assert run.started_at <= run.finished_at


def test_a_load_that_counts_nothing_records_none_not_zero(session):
    attempt(session, DATASET, lambda: None)
    assert _runs(session)[0].rows is None


def test_a_failed_load_rolls_back_alone_and_keeps_its_record(session):
    def load():
        session.add(Rate(series="TESTX", rate_date=date(2999, 1, 1), value=Decimal("0.01"), provenance="SOURCED",
                         source="illustrative"))
        session.flush()
        raise LookupError("the file had no values")

    assert attempt(session, DATASET, load) == "missing (the file had no values)"
    (run,) = _runs(session)
    assert (run.status, run.error) == ("failed", "the file had no values")
    assert session.scalars(select(Rate).where(Rate.series == "TESTX")).all() == []

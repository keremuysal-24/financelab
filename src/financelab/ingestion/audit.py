"""Audit log of loads: every import writes one ImportRun row (what, when, how many rows, ok or failed)."""

from collections.abc import Callable
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from financelab.db.models import ImportRun


def record_import(session: Session, dataset: str, started_at: datetime, *, rows: int | None = None,
                  added: int | None = None, error: str | None = None) -> None:
    """Add one ImportRun row in the caller's transaction (so a run that is rolled back leaves no record)."""
    session.add(ImportRun(dataset=dataset[:200], status="failed" if error else "ok", rows=rows, added=added,
                          error=None if error is None else error[:500], started_at=started_at,
                          finished_at=datetime.now(timezone.utc)))  # not now(): that is the transaction start
    session.flush()


def attempt(session: Session, dataset: str, load: Callable[[], object]) -> str:
    """Run one load in a savepoint: a failure rolls back that load alone and becomes a reason, never a crash.

    Either way the run is recorded, outside the savepoint so a failure keeps its record. A load that returns
    an int reports the rows it received.
    """
    started = datetime.now(timezone.utc)
    try:
        with session.begin_nested():
            result = load()
    except Exception as e:  # any provider failure becomes a reason the user sees, never a crash
        record_import(session, dataset, started, error=str(e) or type(e).__name__)
        return f"missing ({e})"
    record_import(session, dataset, started, rows=result if isinstance(result, int) and not isinstance(result, bool) else None)
    return "ok"

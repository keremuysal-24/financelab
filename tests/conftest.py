import os

import pytest
from sqlalchemy.orm import Session

from financelab.db.session import get_engine

needs_db = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL not set")


@pytest.fixture
def session():
    """A DB session inside a transaction that is rolled back after the test."""
    with get_engine().connect() as conn:
        trans = conn.begin()
        with Session(bind=conn, join_transaction_mode="create_savepoint") as s:
            yield s
        trans.rollback()
